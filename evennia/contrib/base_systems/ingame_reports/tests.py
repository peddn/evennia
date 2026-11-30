from datetime import datetime
from unittest.mock import MagicMock, Mock, patch

from django.test import SimpleTestCase, override_settings

from evennia.comms.models import TempMsg
from evennia.utils import create
from evennia.utils.test_resources import EvenniaCommandTest

from . import menu, reports


class _MockQuerySet(list):
    def order_by(self, *args, **kwargs):
        return self

    def exclude(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self


def _mock_pre(cmdobj):
    """helper to mock at_pre_cmd"""
    cmdobj.hub = Mock()


class TestReportCommands(EvenniaCommandTest):
    @patch.object(create, "create_message", new=MagicMock())
    def test_report_cmd_base(self):
        """verify that the base command functionality works"""
        cmd = reports.ReportCmdBase

        # avoid test side-effects
        with patch.object(cmd, "at_pre_cmd", new=_mock_pre) as _:
            # no arguments
            self.call(cmd(), "", "You must provide a message.")
            # arguments, no target, no target required
            self.call(cmd(), "test", "Your report has been filed.")
            # arguments, custom success message
            custom_success = "custom success message"
            cmd.success_msg = custom_success
            self.call(cmd(), "test", custom_success)
            # arguments, no target, target required
            cmd.require_target = True
            self.call(cmd(), "test", "You must include a target.")

    @patch.object(create, "create_message", new=MagicMock())
    @patch.object(reports, "datetime_format", return_value="now")
    def test_ideas_list(self, mock_datetime_format):
        cmd = reports.CmdIdea

        fake_ideas = _MockQuerySet([TempMsg(message=f"idea {i+1}") for i in range(3)])
        expected = """\
Ideas you've submitted:
  idea 1 (submitted now)
  idea 2 (submitted now)
  idea 3 (submitted now)
"""

        with patch.object(cmd, "at_pre_cmd", new=_mock_pre) as _:
            # submitting an idea
            self.call(cmd(), "", "You must provide a message.")
            # arguments, no target, no target required
            self.call(cmd(), "test", "Thank you for your suggestion!")

            # viewing your submitted ideas
            with patch.object(reports.Msg.objects, "search_message", return_value=fake_ideas):
                self.call(cmd(), "", cmdstring="ideas", msg=expected)

    @patch.object(reports.evmenu, "EvMenu")
    def test_cmd_manage_reports(self, evmenu_mock):
        cmd = reports.CmdManageReports
        hub = Mock()

        with patch.object(reports, "_get_report_hub", return_value=hub) as _:
            # invalid report type fails
            self.call(
                cmd(), "", cmdstring="manage custom", msg="'custom' is not a valid report category."
            )
            # verify valid type triggers evmenu
            self.call(cmd(), "", cmdstring="manage bugs")
            evmenu_mock.assert_called_once_with(
                self.account,
                menu,
                startnode="menunode_list_reports",
                hub=hub,
                persistent=True,
            )


def _mock_report(message, tags=()):
    """helper to create a stand-in for a report Msg"""
    report = Mock()
    report.message = message
    report.date_created = datetime(2024, 5, 4, 12, 0)
    report.senders = ["reporter"]
    report.receivers = []
    report.tags.all.return_value = list(tags)
    report.access.return_value = True
    return report


def _mock_caller(report_count):
    """helper to create a menu user with a hub holding a number of reports"""
    caller = Mock()
    caller.ndb._evmenu.hub.key = "bug_reports"
    caller.ndb._evmenu.report_list = _MockQuerySet(
        [_mock_report(f"report {i+1}") for i in range(report_count)]
    )
    return caller


def _option_keys(options):
    """helper to collect all keys and aliases of the keyed options"""
    keys = []
    for option in options:
        keys.extend(option.get("key", ()))
    return keys


class TestReportStatusTags(SimpleTestCase):
    """verify how the status tags are read from settings"""

    def test_default_tags(self):
        self.assertEqual(menu._load_status_tags(), ("in progress", "rejected", "closed"))

    @override_settings(INGAME_REPORT_STATUS_TAGS=("in progress", "completed"))
    def test_closed_tag_is_always_available(self):
        self.assertEqual(menu._load_status_tags(), ("in progress", "completed", "closed"))

    @override_settings(INGAME_REPORT_STATUS_TAGS=["closed", "in progress"])
    def test_list_setting(self):
        """a list is as valid as a tuple, and must not break loading the module"""
        self.assertEqual(menu._load_status_tags(), ("closed", "in progress"))

    @override_settings(INGAME_REPORT_STATUS_TAGS=("In Progress", " Rejected ", "CLOSED"))
    def test_tags_are_normalized(self):
        """tags are stored stripped and in lowercase, so the settings must match that"""
        self.assertEqual(menu._load_status_tags(), ("in progress", "rejected", "closed"))

    @override_settings(INGAME_REPORT_STATUS_TAGS="closed")
    def test_invalid_setting_falls_back_to_defaults(self):
        with patch.object(menu.logger, "log_warn") as mock_warn:
            self.assertEqual(menu._load_status_tags(), ("in progress", "rejected", "closed"))
        mock_warn.assert_called_once()


@patch.object(menu, "datetime_format", new=Mock(return_value="now"))
class TestReportMenu(SimpleTestCase):
    """verify the output of the report-management menu nodes"""

    def test_list_single_page(self):
        text, options = menu.menunode_list_reports(_mock_caller(3), "")
        self.assertEqual(text, "Managing Bug Reports")
        keys = _option_keys(options)
        self.assertIn("filter", keys)
        self.assertNotIn("next", keys)
        self.assertNotIn("previous", keys)

    def test_list_first_page(self):
        text, options = menu.menunode_list_reports(_mock_caller(12), "")
        self.assertEqual(len([opt for opt in options if "desc" in opt]), 10)
        keys = _option_keys(options)
        self.assertIn("|uN|next 10", keys)
        self.assertIn("n", keys)
        self.assertNotIn("previous", keys)

    def test_list_second_page(self):
        text, options = menu.menunode_list_reports(_mock_caller(12), "", page=1)
        self.assertEqual(len([opt for opt in options if "desc" in opt]), 2)
        keys = _option_keys(options)
        self.assertIn("|uP|nrevious 10", keys)
        self.assertIn("p", keys)
        self.assertNotIn("next", keys)

    def test_list_no_reports(self):
        with patch.object(menu.Msg.objects, "search_message", return_value=_MockQuerySet()):
            text, options = menu.menunode_list_reports(_mock_caller(0), "")
        self.assertEqual(text, "No open Bug Reports at the moment.")
        self.assertEqual(options, {})

    def test_list_filter_without_match(self):
        caller = _mock_caller(2)
        with patch.object(caller.ndb._evmenu.report_list, "filter", return_value=_MockQuerySet()):
            text, options = menu.menunode_list_reports(caller, "", status="rejected")
        self.assertEqual(text, "(No rejected reports)\nManaging Bug Reports")

    def test_list_filter_with_match(self):
        text, options = menu.menunode_list_reports(_mock_caller(2), "", status="closed")
        self.assertEqual(text, "Managing closed Bug Reports")

    def test_paging_keeps_filter(self):
        """moving between pages must stay within the filtered reports"""
        text, options = menu.menunode_list_reports(_mock_caller(12), "", status="closed")
        goto = next(opt["goto"] for opt in options if "next" in opt.get("key", ()))
        self.assertEqual(goto, ("menunode_list_reports", {"page": 1, "status": "closed"}))

        text, options = menu.menunode_list_reports(_mock_caller(12), "", page=1, status="closed")
        self.assertEqual(text, "Managing closed Bug Reports")
        goto = next(opt["goto"] for opt in options if "previous" in opt.get("key", ()))
        self.assertEqual(goto, ("menunode_list_reports", {"page": 0, "status": "closed"}))

    def test_open_reports_exclude_closed_tag(self):
        caller = _mock_caller(2)
        with patch.object(
            caller.ndb._evmenu.report_list, "exclude", return_value=_MockQuerySet()
        ) as mock_exclude:
            menu.menunode_list_reports(caller, "")
        mock_exclude.assert_called_once_with(db_tags__db_key="closed")

    def test_choose_filter(self):
        text, options = menu.menunode_choose_filter(Mock(), "")
        self.assertEqual(text, "View which reports?")
        self.assertEqual(
            [opt["desc"] for opt in options],
            ["in progress", "rejected", "closed", "All open reports"],
        )
        self.assertEqual(options[2]["goto"], ("menunode_list_reports", {"status": "closed"}))

    def test_manage_report(self):
        caller = _mock_caller(1)
        report = _mock_report("the door is stuck", tags=("closed", "report"))
        text, options = menu.menunode_manage_report(caller, "", report)
        self.assertEqual(text, "the door is stuck\nnow by reporter\nclosed and report")
        self.assertEqual(
            [opt["desc"] for opt in options],
            [
                "Mark as in progress",
                "Mark as rejected",
                "Unmark as closed",
                "Manage another report",
            ],
        )
        self.assertEqual(options[2]["goto"][1]["tag"], "closed")
