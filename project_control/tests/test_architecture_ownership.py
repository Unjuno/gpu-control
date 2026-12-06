import ast

from _test_support import ProjectCheckTestCase, ROOT
from project_control.errors import Rejected
from project_control.github_api import NoRedirect, api


class Tests(ProjectCheckTestCase):
    def test_receipt_sanitizer_has_one_owner_and_runner_delegates(self):
        import ast

        runner_path = ROOT / "runner.py"
        receipt_path = ROOT / "receipt.py"
        publisher_path = ROOT / "publisher.py"
        runner_tree = ast.parse(runner_path.read_text(encoding="utf-8"))
        receipt_tree = ast.parse(receipt_path.read_text(encoding="utf-8"))
        publisher_tree = ast.parse(publisher_path.read_text(encoding="utf-8"))
        receipt_owners = [node for node in receipt_tree.body
                          if isinstance(node, ast.FunctionDef) and node.name == "public_receipt"]
        self.assertEqual(len(receipt_owners), 1)
        self.assertFalse(any(isinstance(node, ast.FunctionDef) and node.name == "public_receipt"
                             for node in runner_tree.body))
        self.assertTrue(any(isinstance(node, ast.ImportFrom)
                            and node.module == "project_control.receipt"
                            and any(alias.name == "public_receipt" for alias in node.names)
                            for node in publisher_tree.body))
        main = next(node for node in runner_tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "main")
        runner_environment_reads = {
            node.slice.value for node in ast.walk(main)
            if isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Attribute)
            and isinstance(node.value.value, ast.Name)
            and node.value.value.id == "os"
            and node.value.attr == "environ"
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
        }
        self.assertFalse(runner_environment_reads & {"GITHUB_SHA", "GITHUB_RUN_ID"})
        runner_environment_literals = {
            node.value for node in ast.walk(main)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertFalse(runner_environment_literals & {"GITHUB_SHA", "GITHUB_RUN_ID"})
        self.assertTrue(any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "receipt_base"
            for node in ast.walk(main)
        ))
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                            and node.func.id == "publish_result" for node in ast.walk(main)))
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                            and node.func.id == "public_receipt" for node in ast.walk(publisher_tree)))

    def test_github_transport_and_json_decoder_have_single_owners(self):
        import ast

        runner_tree = ast.parse((ROOT / "runner.py").read_text(encoding="utf-8"))
        command_tree = ast.parse((ROOT / "command.py").read_text(encoding="utf-8"))
        execution_tree = ast.parse((ROOT / "execution.py").read_text(encoding="utf-8"))
        publisher_tree = ast.parse((ROOT / "publisher.py").read_text(encoding="utf-8"))
        workflow_tree = ast.parse((ROOT / "workflow.py").read_text(encoding="utf-8"))
        api_tree = ast.parse((ROOT / "github_api.py").read_text(encoding="utf-8"))
        json_tree = ast.parse((ROOT / "input_json.py").read_text(encoding="utf-8"))
        source_tree = ast.parse((ROOT / "source.py").read_text(encoding="utf-8"))
        api_owners = [node for node in api_tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "api"]
        redirect_owners = [node for node in api_tree.body
                           if isinstance(node, ast.ClassDef) and node.name == "NoRedirect"]
        json_owners = [node for node in json_tree.body
                       if isinstance(node, ast.FunctionDef) and node.name == "load_json"]
        source_owners = [node for node in source_tree.body
                         if isinstance(node, ast.FunctionDef) and node.name == "fetch_sources"]
        command_owners = {
            node.name for node in command_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        command_types = {
            node.name for node in command_tree.body
            if isinstance(node, ast.ClassDef)
        }
        execution_owners = {
            node.name for node in execution_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        publisher_owners = {
            node.name for node in publisher_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        workflow_owners = {
            node.name for node in workflow_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        self.assertEqual(len(api_owners), 1)
        self.assertEqual(len(redirect_owners), 1)
        self.assertEqual(len(json_owners), 1)
        self.assertEqual(len(source_owners), 1)
        self.assertFalse(any(isinstance(node, (ast.FunctionDef, ast.ClassDef))
                             and node.name in {"api", "NoRedirect", "load_json", "fetch_sources",
                                               "parse_request", "validate_event", "verify_live_comment",
                                               "clean_environment", "container_args", "bounded_process", "execute",
                                               "publish_result", "execute_check"}
                             for node in runner_tree.body))
        imported_owners = {
            node.module: {alias.name for alias in node.names}
            for node in runner_tree.body if isinstance(node, ast.ImportFrom)
        }
        self.assertIn("load_json", imported_owners.get("project_control.input_json", set()))
        self.assertIn("execute_check", imported_owners.get("project_control.workflow", set()))
        self.assertIn("validate_event", imported_owners.get("project_control.command", set()))
        self.assertIn("verify_live_comment", imported_owners.get("project_control.command", set()))
        self.assertIn("AdmittedCheck", command_types)
        admitted_check = next(node for node in command_tree.body
                              if isinstance(node, ast.ClassDef) and node.name == "AdmittedCheck")
        self.assertTrue({"source_request", "receipt_base"} <= {
            node.name for node in admitted_check.body if isinstance(node, ast.FunctionDef)
        })
        self.assertTrue({"parse_request", "validate_event", "verify_live_comment"} <= command_owners)
        self.assertEqual(workflow_owners, {"execute_check"})
        self.assertIn("execute", {alias.name for node in workflow_tree.body
                                   if isinstance(node, ast.ImportFrom)
                                   and node.module == "project_control.execution" for alias in node.names})
        self.assertIn("fetch_sources", {alias.name for node in workflow_tree.body
                                         if isinstance(node, ast.ImportFrom)
                                         and node.module == "project_control.source" for alias in node.names})
        self.assertIn("verify_live_comment", {alias.name for node in workflow_tree.body
                                               if isinstance(node, ast.ImportFrom)
                                               and node.module == "project_control.command" for alias in node.names})
        self.assertTrue({"clean_environment", "container_args", "bounded_process", "execute"}
                        <= execution_owners)
        publisher_imports = {
            node.module: {alias.name for alias in node.names}
            for node in publisher_tree.body if isinstance(node, ast.ImportFrom)
        }
        self.assertEqual(publisher_owners, {"publish_result"})
        self.assertIn("api", publisher_imports.get("project_control.github_api", set()))
        self.assertIn("public_receipt", publisher_imports.get("project_control.receipt", set()))
        self.assertIn("publish_result", imported_owners.get("project_control.publisher", set()))

    def test_fixed_api_no_untrusted_hosts(self):
        with self.assertRaises(Rejected): api("https://evil.example/")
        self.assertIsNone(NoRedirect().redirect_request(None, None, None, None, None, "https://example.org"))

