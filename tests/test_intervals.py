import unittest
from datetime import time

from intervals import common_intervals


class CommonIntervalsTests(unittest.TestCase):
    def test_returns_intersection_across_members(self) -> None:
        result = common_intervals(
            [
                [(time(10), time(12)), (time(14), time(16))],
                [(time(11), time(15))],
            ]
        )
        self.assertEqual(
            result,
            [(time(11), time(12)), (time(14), time(15))],
        )

    def test_merges_overlapping_intervals_for_one_member(self) -> None:
        result = common_intervals(
            [
                [(time(9), time(11)), (time(10), time(12))],
                [(time(11), time(13))],
            ]
        )
        self.assertEqual(result, [(time(11), time(12))])

    def test_returns_no_common_time_when_any_member_has_no_availability(self) -> None:
        self.assertEqual(
            common_intervals([[(time(9), time(12))], []]),
            [],
        )


if __name__ == "__main__":
    unittest.main()
