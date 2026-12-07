from django.test import SimpleTestCase

from apps.channels.handles import canonical_url, normalize_handle


class HandleTests(SimpleTestCase):
    def test_instagram(self):
        self.assertEqual(normalize_handle("INSTAGRAM", "@Shop.Name"), "shop.name")
        self.assertEqual(normalize_handle("INSTAGRAM", "https://www.instagram.com/shop.name/?hl=fa"), "shop.name")
        for bad in ["https://evil.example/shop", "فروشگاه", "a b", "", "x" * 31, "shop/../admin"]:
            with self.assertRaises(ValueError, msg=bad):
                normalize_handle("INSTAGRAM", bad)

    def test_telegram(self):
        self.assertEqual(normalize_handle("TELEGRAM", "t.me/My_Shop1"), "my_shop1")
        with self.assertRaises(ValueError):
            normalize_handle("TELEGRAM", "abc")
        with self.assertRaises(ValueError):
            normalize_handle("TELEGRAM", "https://instagram.com/my_shop1")  # دامنه پلتفرم دیگر

    def test_website(self):
        self.assertEqual(normalize_handle("WEBSITE", "https://WWW.Example.com/path?x=1"), "example.com")
        for bad in ["localhost", "1.2.3.4", "exa mple.com", "example.com:8080", "http://", "نمونه.ir", "-bad.com"]:
            with self.assertRaises(ValueError, msg=bad):
                normalize_handle("WEBSITE", bad)

    def test_unknown_platform_and_canonical_url(self):
        with self.assertRaises(ValueError):
            normalize_handle("FACEBOOK", "x")
        self.assertEqual(canonical_url("TELEGRAM", "my_shop1"), "https://t.me/my_shop1")
        self.assertEqual(canonical_url("WEBSITE", "example.com"), "https://example.com")
        self.assertEqual(canonical_url("DIVAR", "abc"), "")  # نشانی نامطمئن ساخته نمی‌شود
