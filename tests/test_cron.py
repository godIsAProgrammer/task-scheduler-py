import unittest
from datetime import datetime, timezone

from task_scheduler.cron import (
    CronUnreachable,
    InvalidCron,
    next_after,
    parse_cron,
    parse_field,
)


class ParseFieldTest(unittest.TestCase):
    def test_star_returns_full_range(self):
        self.assertEqual(set(parse_field("*", 0, 5)), {0, 1, 2, 3, 4, 5})

    def test_single_value(self):
        self.assertEqual(set(parse_field("3", 0, 10)), {3})

    def test_step(self):
        self.assertEqual(set(parse_field("*/5", 0, 19)), {0, 5, 10, 15})

    def test_range(self):
        self.assertEqual(set(parse_field("2-5", 0, 10)), {2, 3, 4, 5})

    def test_list(self):
        self.assertEqual(set(parse_field("1,5,9", 0, 10)), {1, 5, 9})

    def test_value_out_of_range(self):
        with self.assertRaisesRegex(InvalidCron, "out of range"):
            parse_field("99", 0, 5)


class ParseCronTest(unittest.TestCase):
    def test_five_stars(self):
        expr = parse_cron("* * * * *")
        self.assertEqual(len(expr.minute), 60)
        self.assertEqual(len(expr.hour), 24)

    def test_daily_9am(self):
        expr = parse_cron("0 9 * * *")
        self.assertEqual(set(expr.minute), {0})
        self.assertEqual(set(expr.hour), {9})

    def test_step_5min(self):
        expr = parse_cron("*/5 * * * *")
        self.assertEqual(set(expr.minute), {0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55})

    def test_wrong_field_count(self):
        with self.assertRaisesRegex(InvalidCron, "5 fields"):
            parse_cron("0 9 *")

    def test_invalid_number(self):
        with self.assertRaisesRegex(InvalidCron, "invalid"):
            parse_cron("a 9 * * *")

    def test_step_zero_propagates_range_error(self):
        # NOTE: parse_field 故意没在 step<=0 时早返回，让 range(start, end+1, 0)
        # 在 set.update 那里抛 ValueError，再被 parse_cron 包成 InvalidCron。
        with self.assertRaises(InvalidCron):
            parse_cron("*/0 * * * *")


class NextAfterTest(unittest.TestCase):
    def test_daily_9am_next_day(self):
        expr = parse_cron("0 9 * * *")
        now = datetime(2026, 5, 9, 14, 30, tzinfo=timezone.utc)
        nxt = next_after(now, expr)
        self.assertEqual(nxt, datetime(2026, 5, 10, 9, 0, tzinfo=timezone.utc))

    def test_every_5_minutes(self):
        expr = parse_cron("*/5 * * * *")
        now = datetime(2026, 5, 9, 14, 32, tzinfo=timezone.utc)
        nxt = next_after(now, expr)
        self.assertEqual(nxt, datetime(2026, 5, 9, 14, 35, tzinfo=timezone.utc))

    def test_unreachable(self):
        # 2 月 31 日不存在，应在扫描窗口内找不到。
        expr = parse_cron("30 2 31 2 *")
        now = datetime(2026, 5, 9, 0, 0, tzinfo=timezone.utc)
        with self.assertRaises(CronUnreachable):
            next_after(now, expr)


if __name__ == "__main__":
    unittest.main()
