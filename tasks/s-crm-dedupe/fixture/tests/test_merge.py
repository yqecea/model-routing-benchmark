import unittest

from crm_dedupe import merge_customers


class Merge(unittest.TestCase):
    def test_email_case(self):
        recs = [{"id": 1, "email": "A@x.io"}, {"id": 2, "email": " a@x.io "}, {"id": 3, "email": "b@x.io"}]
        self.assertEqual(merge_customers(recs), [[1, 2], [3]])

    def test_transitive(self):
        recs = [{"id": 1, "email": "a@x.io"}, {"id": 2, "email": "a@x.io", "phone": "8-700-1"},
                {"id": 3, "phone": "87001"}]
        self.assertEqual(merge_customers(recs), [[1, 2, 3]])


if __name__ == "__main__":
    unittest.main()
