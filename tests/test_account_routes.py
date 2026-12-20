"""Signing in with a username, the account menu's data, and changing your own password."""

import json
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import auth, store
from pdf_podcast.accounts import Accounts
from tests.auth_helpers import FAST, PASSWORD, ServerCase, seed_account

NEW = "a brand new password"


class AccountCase(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        self.sam = seed_account(self.auth_dir, "sam")
        self.client.get("/")  # the server makes its stand-in password record on the first request

    def sign_in(self, username="owner", password=PASSWORD, client=None):
        client = client or self.new_client()
        client.sign_in(password, username=username)
        return client

    def change(self, client, current, new, **kw):
        return client.request("POST", "/api/account/password", {"current": current, "new": new}, **kw)


class SignInTests(AccountCase):
    def test_a_member_signs_in_as_themselves_in_any_case_with_padding(self):
        for typed in ("sam", "SAM", "  Sam  "):
            client = self.sign_in(typed)
            self.assertEqual(client.call("GET", "/api/account")["username"], "sam", typed)
        self.assertEqual(self.sign_in("owner").call("GET", "/api/account")["username"], "owner")

    def test_wrong_password_unknown_name_and_disabled_account_all_look_the_same(self):
        Accounts(self.auth_dir, n=FAST).add("off", PASSWORD)
        Accounts(self.auth_dir, n=FAST).set_active("off", False)
        answers = []
        for username, password in (("sam", "wrong horse battery"), ("nobody", PASSWORD), ("off", PASSWORD), ("owner", "wrong horse battery")):
            client = self.new_client()
            client.extra = {"CF-Connecting-IP": f"203.0.113.{len(answers) + 10}"}
            reply = client.form("/signin", {"username": username, "password": password})
            self.assertEqual(reply.status, 401, username)
            self.assertNotIn("Set-Cookie", reply.headers)
            answers.append(reply.text().replace(f'value="{username}"', 'value="NAME"'))
        for other in answers[1:]:
            self.assertEqual(other, answers[0])

    def test_each_of_those_runs_exactly_one_scrypt(self):
        Accounts(self.auth_dir, n=FAST).add("off", PASSWORD)
        Accounts(self.auth_dir, n=FAST).set_active("off", False)
        real = auth._scrypt
        for i, (username, password) in enumerate((("sam", "wrong horse battery"), ("nobody", PASSWORD), ("off", PASSWORD), ("sam", PASSWORD))):
            calls = []

            def counting(*args, **kwargs):
                calls.append(1)
                return real(*args, **kwargs)

            client = self.new_client()
            client.extra = {"CF-Connecting-IP": f"203.0.113.{i + 40}"}
            with mock.patch("pdf_podcast.auth._scrypt", counting):
                client.form("/signin", {"username": username, "password": password})
            self.assertEqual(len(calls), 1, username)

    def test_the_username_stays_in_the_form_and_is_escaped(self):
        reply = self.new_client().form("/signin", {"username": 'sam"><script>x</script>', "password": "wrong horse battery"})
        self.assertEqual(reply.status, 401)
        text = reply.text()
        self.assertNotIn("<script>x", text)
        self.assertIn("&quot;&gt;&lt;script&gt;", text)
        reply = self.new_client().form("/signin", {"username": "sam", "password": "wrong horse battery"})
        self.assertIn('value="sam"', reply.text())
        self.assertIn('data-state="wrong"', reply.text())

    def test_five_misses_across_different_names_lock_the_address(self):
        client = self.new_client()
        for name in ("a1", "b2", "c3", "d4", "sam"):
            self.assertEqual(client.form("/signin", {"username": name, "password": "wrong horse battery"}).status, 401)
        locked = client.form("/signin", {"username": "sam", "password": PASSWORD})
        self.assertEqual(locked.status, 429)
        self.assertEqual(locked.headers["Retry-After"], "900")

    def test_a_burst_of_parallel_guesses_cannot_get_past_five_hashes(self):
        real, calls, results = auth._scrypt, [], []

        def counting(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        gate = threading.Barrier(15)

        def guess():
            client = self.new_client()
            gate.wait()
            results.append(client.form("/signin", {"username": "sam", "password": "wrong horse battery"}).status)

        with mock.patch("pdf_podcast.auth._scrypt", counting):
            threads = [threading.Thread(target=guess) for _ in range(15)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(sorted(results), [401] * 5 + [429] * 10)
        self.assertEqual(len(calls), 5, "only five tries were ever hashed")

    def test_an_empty_username_or_password_is_refused(self):
        for fields in ({"username": "", "password": PASSWORD}, {"username": "sam", "password": ""}, {"username": "   ", "password": PASSWORD}, {"password": PASSWORD}):
            self.assertEqual(self.new_client().form("/signin", fields).status, 401, fields)

    def test_an_account_added_while_the_server_runs_signs_in_without_a_restart(self):
        self.assertEqual(self.new_client().form("/signin", {"username": "kim", "password": PASSWORD}).status, 401)
        Accounts(self.auth_dir, n=FAST).add("kim", PASSWORD)
        self.assertEqual(self.sign_in("kim").call("GET", "/api/account")["username"], "kim")

    def test_disabling_signs_out_on_the_next_request_and_enabling_does_not_bring_it_back(self):
        client = self.sign_in("sam")
        Accounts(self.auth_dir, n=FAST).set_active("sam", False)
        self.assertEqual(client.get("/api/episodes").status, 401)
        Accounts(self.auth_dir, n=FAST).set_active("sam", True)
        self.assertEqual(client.get("/api/episodes").status, 401)
        self.sign_in("sam", client=client)
        self.assertEqual(client.get("/api/episodes").status, 200)

    def test_removing_signs_out_on_the_next_request(self):
        client = self.sign_in("sam")
        Accounts(self.auth_dir, n=FAST).remove("sam")
        self.assertEqual(client.get("/api/episodes").status, 401)
        self.assertEqual(self.new_client().form("/signin", {"username": "sam", "password": PASSWORD}).status, 401)

    def test_a_password_set_from_the_command_line_signs_out_only_that_person(self):
        member, owner = self.sign_in("sam"), self.sign_in("owner")
        self.change_password("another long password", username="sam")
        self.assertEqual(member.get("/api/episodes").status, 401)
        self.assertEqual(owner.get("/api/episodes").status, 200)


class AccountInfoTests(AccountCase):
    def test_the_shape_for_the_owner_and_for_a_member(self):
        owner = self.sign_in("owner").call("GET", "/api/account")
        self.assertEqual((owner["username"], owner["role"], owner["usage"]), ("owner", "owner", None))
        member = self.sign_in("sam").call("GET", "/api/account")
        self.assertEqual((member["username"], member["role"]), ("sam", "member"))
        self.assertEqual(set(member), {"username", "role", "usage"})

    def test_it_needs_a_session(self):
        self.assertEqual(self.new_client().get("/api/account").status, 401)
        self.assertEqual(self.new_client().request("POST", "/api/account/password", {"current": "x", "new": NEW}).status, 401)


class RequestErrorTests(AccountCase):
    def test_a_body_that_is_not_json_says_so_for_a_member_too(self):
        member = self.sign_in("sam")
        episode = member.call("POST", "/api/episodes", {"text": "One paragraph here.\n\nAnother."})["id"]
        for method, path in (("POST", "/api/episodes/link"), ("PUT", f"/api/episodes/{episode}/script"), ("POST", f"/api/episodes/{episode}/script")):
            reply = member.request(method, path, raw=b"{nope", headers={"Content-Type": "application/json"})
            self.assertEqual((reply.status, reply.json()), (400, {"error": "The request was not JSON."}), path)

    def test_a_pdf_that_cannot_be_read_leaves_nothing_behind_in_the_episode(self):
        member = self.sign_in("sam")
        episode = member.call("POST", "/api/episodes", {"text": "One paragraph here.\n\nAnother."})["id"]
        reply = member.request("POST", f"/api/episodes/{episode}/sources?name=broken.pdf", raw=b"%PDF-1.4 not really a pdf", headers={"Content-Type": "application/pdf"})
        self.assertGreaterEqual(reply.status, 400)
        folder = store.account_root(self.sam["id"]) / episode
        self.assertEqual(list(folder.glob("*.pdf")), [])


class PageTests(AccountCase):
    def test_the_app_page_says_whose_browser_storage_it_is(self):
        import hashlib
        import re

        for who, record, role in (("owner", self.account, "owner"), ("sam", self.sam, "member")):
            page = self.sign_in(who).get("/").text()
            self.assertNotIn("{{", page)
            match = re.search(r'<meta name="readcast-account" content="([0-9a-f]*)" data-role="(\w*)">', page)
            self.assertEqual(match.groups(), (hashlib.sha256(record["id"].encode()).hexdigest()[:12], role))
            self.assertIn("private", self.sign_in(who).get("/").headers["Cache-Control"])
        self.assertNotEqual(self.sign_in("owner").get("/").text(), self.sign_in("sam").get("/").text())


class ChangePasswordTests(AccountCase):
    def test_success_gives_this_device_a_new_session_and_ends_the_persons_other_ones(self):
        here, elsewhere = self.sign_in("sam"), self.sign_in("sam")
        other_person = self.sign_in("owner")
        old = here.cookie
        reply = self.change(here, PASSWORD, NEW)
        self.assertEqual((reply.status, reply.json()), (200, {"ok": True}))
        self.assertNotEqual(here.cookie, old)
        self.assertIn("HttpOnly", reply.headers["Set-Cookie"])
        self.assertEqual(here.get("/api/episodes").status, 200)
        self.assertEqual(elsewhere.get("/api/episodes").status, 401)
        self.assertEqual(other_person.get("/api/episodes").status, 200)
        self.assertEqual(self.new_client().form("/signin", {"username": "sam", "password": PASSWORD}).status, 401)
        self.sign_in("sam", NEW)

    def test_the_owner_can_change_their_own(self):
        owner = self.sign_in("owner")
        self.assertEqual(self.change(owner, PASSWORD, NEW).status, 200)
        self.sign_in("owner", NEW)
        self.assertEqual(self.sign_in("sam").get("/api/episodes").status, 200)

    def test_a_wrong_current_password_is_403_not_401_and_counts_as_a_miss(self):
        client = self.sign_in("sam")
        reply = self.change(client, "wrong horse battery", NEW)
        self.assertEqual((reply.status, reply.json()), (403, {"error": "Your current password isn't right."}))
        self.assertEqual(client.get("/api/episodes").status, 200, "still signed in")
        for _ in range(3):
            self.assertEqual(self.change(client, "wrong horse battery", NEW).status, 403)
        self.assertEqual(self.change(client, "wrong horse battery", NEW).status, 403)  # the fifth miss in all
        blocked = self.change(client, PASSWORD, NEW)
        self.assertEqual(blocked.status, 429)
        self.assertRegex(blocked.json()["error"], r"^Too many tries\. Try again in \d+ minutes?\.$")
        self.assertEqual(blocked.headers["Retry-After"], "900")
        self.assertEqual(client.get("/api/episodes").status, 200, "a blocked person stays signed in")
        self.assertEqual(self.new_client().form("/signin", {"username": "sam", "password": PASSWORD}).status, 429, "sign-in shares the same limit")

    def test_five_parallel_wrong_tries_cannot_get_past_five(self):
        clients = [self.sign_in("sam") for _ in range(2)]
        results = []

        def guess(i):
            results.append(self.change(clients[i % 2], "wrong horse battery", NEW).status)

        threads = [threading.Thread(target=guess, args=(i,)) for i in range(14)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [403] * 5 + [429] * 9)

    def test_a_blocked_address_is_turned_away_before_any_hashing(self):
        client = self.sign_in("sam")
        for _ in range(5):
            self.change(client, "wrong horse battery", NEW)
        real = auth._scrypt
        calls = []
        with mock.patch("pdf_podcast.auth._scrypt", lambda *a, **k: (calls.append(1), real(*a, **k))[1]):
            self.assertEqual(self.change(client, PASSWORD, NEW).status, 429)
        self.assertEqual(calls, [])

    def test_a_right_current_password_clears_the_misses(self):
        client = self.sign_in("sam")
        for _ in range(4):
            self.assertEqual(self.change(client, "wrong horse battery", NEW).status, 403)
        self.assertEqual(self.change(client, PASSWORD, NEW).status, 200)
        for _ in range(4):
            self.assertEqual(self.change(client, "wrong horse battery", "yet another password").status, 403)

    def test_bad_new_passwords_are_400_and_look_at_nothing_else(self):
        client = self.sign_in("sam")
        for bad in ("a" * 7, "x" * 1025, " " * 8, " " * 12, ""):
            reply = self.change(client, "wrong horse battery", bad)
            self.assertEqual(reply.status, 400, bad[:5])
            self.assertIn("password", reply.json()["error"].lower())
        self.assertEqual(self.change(client, PASSWORD, "x" * 1024).status, 200)
        self.assertEqual(self.change(client, "x" * 1024, "y" * 8).status, 200)
        self.assertEqual(self.change(client, "y" * 8, "  spaces kept  ").status, 200)
        self.sign_in("sam", "  spaces kept  ")

    def test_the_server_says_8_to_1024_and_only_spaces(self):
        client = self.sign_in("sam")
        for bad in ("a" * 7, "x" * 1025, ""):
            self.assertEqual(self.change(client, PASSWORD, bad).json()["error"], "The password must be 8 to 1,024 characters.")
        self.assertEqual(self.change(client, PASSWORD, " " * 8).json()["error"], "The password can't be only spaces.")

    def test_8_characters_are_accepted_the_session_stays_and_the_new_password_signs_in(self):
        client = self.sign_in("sam")
        self.assertEqual(self.change(client, PASSWORD, "a" * 8).status, 200)
        self.assertEqual(client.get("/api/account").status, 200)
        self.sign_in("sam", "a" * 8)

    def test_bad_new_passwords_never_count_as_guesses(self):
        client = self.sign_in("sam")
        for bad in ("a" * 7, " " * 8, "x" * 1025, "", "b" * 7, " " * 9, "c" * 1026):
            self.assertEqual(self.change(client, "wrong horse battery", bad).status, 400)
        self.assertEqual(self.change(client, PASSWORD, "d" * 8).status, 200)

    def test_odd_bodies(self):
        client = self.sign_in("sam")
        self.assertEqual(client.request("POST", "/api/account/password", raw=b"{nope").status, 400)
        self.assertEqual(client.request("POST", "/api/account/password", {"current": 1, "new": NEW}).status, 400)
        self.assertEqual(client.request("POST", "/api/account/password", [1]).status, 400)
        self.assertEqual(client.request("POST", "/api/account/password", {"current": "x" * 5000, "new": NEW}).status, 413)
        self.assertEqual(client.request("POST", "/api/account/password", raw=b"", headers={"Content-Length": "abc"}).status, 400)
        self.assertEqual(client.get("/api/episodes").status, 200)

    def test_it_has_to_come_from_this_site(self):
        client = self.sign_in("sam")
        self.assertEqual(self.change(client, PASSWORD, NEW, same_origin=False).status, 403)
        self.sign_in("sam")

    def test_the_stored_password_is_replaced_not_kept_beside_the_new_one(self):
        client = self.sign_in("sam")
        self.change(client, PASSWORD, NEW)
        record = json.loads((self.auth_dir / "accounts.json").read_text())["accounts"][self.sam["id"]]
        self.assertTrue(auth.verify_password(record, NEW))
        self.assertFalse(auth.verify_password(record, PASSWORD))
        self.assertEqual(record["generation"], self.sam["generation"] + 1)


if __name__ == "__main__":
    unittest.main()
