import hashlib
import unittest

from apps.core.captcha import check_solution, create_challenge, leading_zero_bits

KEY = "unit-test-key"


def solve(ch, start=0):
    n = start
    while True:
        d = hashlib.sha256(f"{ch['salt']}:{n}".encode()).digest()
        if leading_zero_bits(d) >= ch["bits"]:
            return {**ch, "nonce": n}
        n += 1


class CaptchaTests(unittest.TestCase):
    def test_leading_zero_bits(self):
        self.assertEqual(leading_zero_bits(b"\x00\x00\xff"), 16)
        self.assertEqual(leading_zero_bits(b"\x0f"), 4)
        self.assertEqual(leading_zero_bits(b"\x80"), 0)
        self.assertEqual(leading_zero_bits(b"\x00\x01"), 15)

    def test_valid_solution(self):
        ch = create_challenge(KEY, 10)
        self.assertTrue(check_solution(KEY, solve(ch), 10))

    def test_wrong_nonce_or_tampering_or_low_difficulty_rejected(self):
        ch = create_challenge(KEY, 12)
        good = solve(ch)
        bad = dict(good, nonce=good["nonce"] + 1)
        while leading_zero_bits(hashlib.sha256(f"{bad['salt']}:{bad['nonce']}".encode()).digest()) >= 12:
            bad["nonce"] += 1
        self.assertFalse(check_solution(KEY, bad, 12))
        self.assertFalse(check_solution(KEY, dict(good, bits=4), 4))               # کاهش سختی بدون امضا
        self.assertFalse(check_solution(KEY, dict(good, exp=good["exp"] + 999), 12))  # تغییر انقضا
        self.assertFalse(check_solution("other-key", good, 12))                      # کلید دیگر
        low = create_challenge(KEY, 6)
        self.assertFalse(check_solution(KEY, solve(low), 12))                        # چالش آسان‌تر از حداقل سرور

    def test_expired(self):
        ch = create_challenge(KEY, 8, ttl=10, now=1000)
        self.assertFalse(check_solution(KEY, solve(ch), 8, now=2000))
        self.assertTrue(check_solution(KEY, solve(ch), 8, now=1005))

    def test_malformed_inputs(self):
        for bad in [None, {}, "x", {"salt": "a"}, {"salt": "z" * 32, "bits": "x", "exp": 1, "sig": "a", "nonce": 1},
                    {"salt": "z" * 32, "bits": 8, "exp": 99999999999, "sig": "a", "nonce": -1}]:
            self.assertFalse(check_solution(KEY, bad, 8))


if __name__ == "__main__":
    unittest.main()
