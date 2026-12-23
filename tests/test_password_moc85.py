import unittest

from practice.student_accounts import PASSWORDS, hash_password, verify_password


class PasswordPolicyTest(unittest.TestCase):
    def test_new_password_boundaries(self):
        for value in ("abcde", "x" * 19, " " * 6):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "6–18"):
                hash_password(value)
        for value in ("abc123", "a" * 18):
            self.assertTrue(verify_password(hash_password(value), value))

    def test_existing_long_password_still_authenticates(self):
        old = "existing-password-85"
        self.assertTrue(verify_password(PASSWORDS.hash(old), old))
