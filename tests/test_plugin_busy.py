"""Кнопки при занятом KiCad (AS_BUSY). Запуск Python-ом KiCad из папки практикума:

  "<KiCad>/bin/python.exe" tests/test_plugin_busy.py

Окна и KiCad подменены заглушками: проверяется логика повторов, а не сам KiCad.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugin"))
import praktikum_check  # noqa: E402
import praktikum_common as pc  # noqa: E402
import praktikum_hint  # noqa: E402
from kipy.errors import ApiError  # noqa: E402
from kipy.proto.common import ApiStatusCode  # noqa: E402

BUSY = ApiError("KiCad returned error: KiCad is busy and cannot respond to API requests right now",
                code=ApiStatusCode.AS_BUSY)
PASSED = {"ok": True, "id": "001", "level": 1, "passed": True, "new_errors": {}, "report": "C:/r.html",
          "defects": [{"fixed": True, "title": "t", "detail": "d"}]}


class Busy(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(pc, "BUSY_PAUSE", 0)
        p.start()
        self.addCleanup(p.stop)

    def check(self, save_effect, retry):
        board = mock.Mock()
        board.save.side_effect = save_effect
        with mock.patch.object(praktikum_check, "kicad_board", return_value=(None, board)), \
                mock.patch.object(praktikum_check, "board_path", return_value="x"), \
                mock.patch.object(praktikum_check, "core", return_value=PASSED) as core, \
                mock.patch.object(praktikum_check, "show") as show, \
                mock.patch.object(pc, "show") as errshow, \
                mock.patch.object(pc, "ask_retry", side_effect=retry) as ask:
            pc.run(praktikum_check.main)
        return board, core, show, errshow, ask

    def test_short_busy_is_retried_without_question(self):
        board, core, show, errshow, ask = self.check([BUSY, BUSY, None], [])
        self.assertEqual(board.save.call_count, 3)
        ask.assert_not_called()
        self.assertIn("выполнено", show.call_args[0][1])

    def test_long_busy_asks_and_continues_after_esc(self):
        board, core, show, errshow, ask = self.check([BUSY] * pc.BUSY_TRIES + [None], [True])
        ask.assert_called_once()
        show.assert_called_once()
        errshow.assert_not_called()

    def test_cancel_is_quiet_and_does_not_check_unsaved_board(self):
        board, core, show, errshow, ask = self.check([BUSY] * 100, [False])
        core.assert_not_called()
        show.assert_not_called()
        errshow.assert_not_called()

    def test_other_errors_are_not_retried(self):
        err = ApiError("bad", code=ApiStatusCode.AS_BAD_REQUEST)
        board, core, show, errshow, ask = self.check([err], [])
        self.assertEqual(board.save.call_count, 1)
        errshow.assert_called_once()

    def test_hint_text_survives_cancelled_selection(self):
        res = {"ok": True, "defect_no": 1, "level": 2, "texts": ["a", "b"],
               "select": {"refs": ["R1"], "pos": [1, 2]}, "report": "r"}
        with mock.patch.object(praktikum_hint, "kicad_board", return_value=(None, mock.Mock())), \
                mock.patch.object(praktikum_hint, "board_path", return_value="x"), \
                mock.patch.object(praktikum_hint, "core", return_value=res), \
                mock.patch.object(praktikum_hint, "select_refs", side_effect=pc.Cancelled), \
                mock.patch.object(praktikum_hint, "show") as show:
            pc.run(praktikum_hint.main)
        self.assertIn("X=1", show.call_args[0][1])


if __name__ == "__main__":
    unittest.main()
