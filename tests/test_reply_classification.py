import unittest

from backend.main import classify_reply


class ReplyClassificationTests(unittest.TestCase):
    def test_interested_reply(self):
        self.assertEqual(classify_reply("Yes, we are interested. Let's proceed."), "Interested")

    def test_not_interested_reply(self):
        self.assertEqual(classify_reply("No thanks, we are not interested."), "Not Interested")

    def test_price_negotiation(self):
        self.assertEqual(classify_reply("Can you offer a lower price or discount?"), "Price Negotiation")

    def test_out_of_office(self):
        self.assertEqual(classify_reply("I am out of office and will return next week."), "Out of Office")

    def test_unknown_reply(self):
        self.assertEqual(classify_reply("Hello there."), "General Reply")


if __name__ == "__main__":
    unittest.main()
