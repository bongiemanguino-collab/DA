import unittest

from bot.core import OrderingBot, parse_pack_size
from bot.inventory import InMemoryInventory
from bot.whatsapp import DryRunSender

TEST_NUMBER = "+14155550123"  # example test number


class PackSizeTests(unittest.TestCase):
    def setUp(self):
        self.inventory = InMemoryInventory({4: 20, 8: 15, 12: 10})
        self.sender = DryRunSender()
        self.bot = OrderingBot(self.inventory, self.sender)

    def test_parse_variants(self):
        self.assertEqual(parse_pack_size("ORDER 8"), 8)
        self.assertEqual(parse_pack_size("8-class pack please"), 8)
        self.assertEqual(parse_pack_size("I want 12 classes"), 12)
        self.assertIsNone(parse_pack_size("hello"))

    def test_non_pack_size_rejected_nothing_deducted(self):
        result = self.bot.handle_order_message(TEST_NUMBER, "I want 5 classes")
        self.assertFalse(result.accepted)
        self.assertIn("4, 8, 12", result.reply_text)
        self.assertEqual(self.inventory.spots, {4: 20, 8: 15, 12: 10})
        self.assertEqual(self.sender.sent, [])

    def test_valid_order_waits_for_approval(self):
        result = self.bot.handle_order_message(
            TEST_NUMBER, "ORDER 8", customer_name="Bongie"
        )
        self.assertTrue(result.accepted)
        # No deduction and no confirmation before approval.
        self.assertEqual(self.inventory.spots_remaining(8), 15)
        self.assertEqual(self.sender.sent, [])

    def test_approval_deducts_one_spot_and_sends_confirmation(self):
        result = self.bot.handle_order_message(
            TEST_NUMBER, "ORDER 8", customer_name="Bongie"
        )
        order = self.bot.approve_order(result.order.order_id)
        self.assertEqual(order.status, "confirmed")
        self.assertEqual(self.inventory.spots, {4: 20, 8: 14, 12: 10})
        self.assertEqual(len(self.sender.sent), 1)
        to, text = self.sender.sent[0]
        self.assertEqual(to, TEST_NUMBER)
        self.assertIn("8-class pack ($140)", text)
        self.assertIn("Spots remaining for the 8-class pack: 14", text)

    def test_rejection_deducts_nothing_and_sends_nothing(self):
        result = self.bot.handle_order_message(TEST_NUMBER, "ORDER 12")
        self.bot.reject_order(result.order.order_id)
        self.assertEqual(self.inventory.spots, {4: 20, 8: 15, 12: 10})
        self.assertEqual(self.sender.sent, [])

    def test_sold_out_pack_rejected(self):
        self.inventory.spots[4] = 0
        result = self.bot.handle_order_message(TEST_NUMBER, "ORDER 4")
        self.assertFalse(result.accepted)
        self.assertIn("sold out", result.reply_text)


if __name__ == "__main__":
    unittest.main()
