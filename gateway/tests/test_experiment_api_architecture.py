import ast

from gateway_architecture_test_support import gateway_module_tree


def test_experiment_input_contracts_have_one_owner() -> None:
    facade = gateway_module_tree("experiment_api.py")
    contracts = gateway_module_tree("experiment_api_contracts.py")
    protocol = gateway_module_tree("protocol.py")

    assert {node.name for node in contracts.body if isinstance(node, ast.ClassDef)} == {
        "StrictInput", "EmptyInput", "PrepareInput", "RunInput", "ArtifactInput",
        "SubmitInput", "ListInput",
    }
    assert not any(isinstance(node, ast.ClassDef) for node in facade.body)
    protocol_contract_imports = {
        alias.name for node in protocol.body
        if isinstance(node, ast.ImportFrom) and node.module == "experiment_api_contracts"
        for alias in node.names
    }
    assert {"EmptyInput", "PrepareInput", "RunInput", "ArtifactInput", "SubmitInput", "ListInput"} <= protocol_contract_imports


def test_experiment_capabilities_are_owned_by_read_model() -> None:
    facade = gateway_module_tree("experiment_api.py")
    capability = gateway_module_tree("experiment_capabilities.py")

    assert any(isinstance(node, ast.FunctionDef) and node.name == "build_capabilities"
               for node in capability.body)
    assert not any(isinstance(node, ast.FunctionDef) and node.name == "build_capabilities"
                   for node in facade.body)
    calls = {node.func.id for node in ast.walk(facade)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert "build_capabilities" in calls


def test_local_cpu_plan_build_and_policy_evaluation_have_one_owner() -> None:
    admission = gateway_module_tree("admission.py")
    capabilities = gateway_module_tree("experiment_capabilities.py")
    prepare = gateway_module_tree("experiment_local_cpu_prepare.py")

    admission_functions = {
        node.name for node in admission.body if isinstance(node, ast.FunctionDef)
    }
    for consumer in (capabilities, prepare):
        imports = {
            alias.name for node in consumer.body
            if isinstance(node, ast.ImportFrom) and node.module == "admission"
            for alias in node.names
        }
        calls = {
            node.func.id for node in ast.walk(consumer)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        assert "evaluate_local_cpu_plan" in imports
        assert "evaluate_local_cpu_plan" in calls
        assert not {"plan_for_workload", "evaluate_admission"} & imports
    assert "evaluate_local_cpu_plan" in admission_functions


def test_experiment_prepare_use_case_owns_registration_and_admission_resolution() -> None:
    facade = gateway_module_tree("experiment_api.py")
    prepare = gateway_module_tree("experiment_prepare.py")
    gpu_prepare = gateway_module_tree("experiment_gpu_prepare.py")
    cpu_prepare = gateway_module_tree("experiment_local_cpu_prepare.py")
    contracts = gateway_module_tree("experiment_api_contracts.py")

    prepare_imports = {
        node.module for node in prepare.body if isinstance(node, ast.ImportFrom)
    }
    facade_imported_names = {
        alias.name for node in facade.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    prepare_functions = {
        node.name for node in prepare.body if isinstance(node, ast.FunctionDef)
    }
    gpu_functions = {node.name for node in gpu_prepare.body if isinstance(node, ast.FunctionDef)}
    cpu_functions = {node.name for node in cpu_prepare.body if isinstance(node, ast.FunctionDef)}
    facade_calls = {node.func.id for node in ast.walk(facade)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    contract_assignments = {
        target.id for node in contracts.body
        if isinstance(node, ast.Assign)
        for target in node.targets if isinstance(target, ast.Name)
    }
    summary_owners = [
        target.id for node in contracts.body
        if isinstance(node, ast.Assign)
        for target in node.targets if isinstance(target, ast.Name)
        and target.id == "STATE_SUMMARY"
    ]

    assert "prepare_experiment" in prepare_functions
    assert {"experiment_gpu_prepare", "experiment_local_cpu_prepare"} <= prepare_imports
    assert "prepare_gpu_experiment" in gpu_functions
    assert "prepare_local_cpu_experiment" in cpu_functions
    assert not {"admission", "provider_selection", "artifacts"} & prepare_imports
    assert "prepare_experiment" in facade_imported_names & facade_calls
    assert not {"PrepareInput", "plan_for_selected_gpu", "select_registered_candidate"} & facade_imported_names
    assert "STATE_SUMMARY" in contract_assignments and len(summary_owners) == 1


def test_experiment_list_read_model_owns_cursor_and_owner_scoped_query() -> None:
    facade = gateway_module_tree("experiment_api.py")
    listing = gateway_module_tree("experiment_list.py")

    facade_imports = {
        alias.name for node in facade.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    list_functions = {
        node.name for node in listing.body if isinstance(node, ast.FunctionDef)
    }
    list_imports = {
        alias.name for node in listing.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    facade_calls = {node.func.id for node in ast.walk(facade)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}

    assert {"encode_cursor", "decode_cursor", "list_experiments"} <= list_functions
    assert "list_experiments" in facade_imports & facade_calls
    assert {"ListInput", "runs", "canonical_json_bytes"} <= list_imports
    assert not {"ListInput", "decode_cursor", "encode_cursor"} & facade_imports

    list_calls = {node.func.attr for node in ast.walk(listing)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
    assert "worker_heartbeat" in list_calls
    assert "list" not in list_calls


def test_experiment_run_tools_own_status_result_and_cancel_projection() -> None:
    facade = gateway_module_tree("experiment_api.py")
    run_tools = gateway_module_tree("experiment_run_api.py")

    facade_imports = {
        alias.name for node in facade.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    run_imports = {
        alias.name for node in run_tools.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    run_functions = {
        node.name for node in run_tools.body if isinstance(node, ast.FunctionDef)
    }
    facade_calls = {node.func.id for node in ast.walk(facade)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}

    assert "invoke_run_tool" in run_functions
    assert "invoke_run_tool" in facade_imports & facade_calls
    assert {"RunInput", "STATE_SUMMARY", "TERMINAL_RUN_STATES"} <= run_imports
    assert not {"RunInput", "RUN_CLEANUP_STATE_UNKNOWN"} & facade_imports


def test_experiment_artifact_owner_keeps_cleanup_and_blob_verification_together() -> None:
    facade = gateway_module_tree("experiment_api.py")
    artifact = gateway_module_tree("experiment_artifact_api.py")

    facade_imports = {
        alias.name for node in facade.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    artifact_imports = {
        alias.name for node in artifact.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    artifact_functions = {
        node.name for node in artifact.body if isinstance(node, ast.FunctionDef)
    }
    facade_calls = {node.func.id for node in ast.walk(facade)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}

    assert "read_experiment_artifact" in artifact_functions
    assert "read_experiment_artifact" in facade_imports & facade_calls
    assert {"ArtifactInput", "ArtifactStore", "RUN_CLEANUP_SETTLED_STATES"} <= artifact_imports
    assert not {"ArtifactInput", "ArtifactStore", "RUN_CLEANUP_SETTLED_STATES"} & facade_imports


def test_service_submit_delegates_to_the_exact_plan_submission_gate() -> None:
    service = gateway_module_tree("service.py")
    submission = gateway_module_tree("experiment_submission.py")
    service_class = next(node for node in service.body
                         if isinstance(node, ast.ClassDef) and node.name == "ExperimentService")
    submit_method = next(node for node in service_class.body
                         if isinstance(node, ast.FunctionDef) and node.name == "submit")
    submit_calls = [node for node in ast.walk(submit_method)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
    submission_functions = {
        node.name for node in submission.body if isinstance(node, ast.FunctionDef)
    }
    submission_imports = {
        alias.name for node in submission.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    owns_atomic_reservation = any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "transaction"
        for node in ast.walk(submission)
    )

    assert "submit_experiment" in submission_functions
    assert len(submit_calls) == 1 and submit_calls[0].func.id == "submit_experiment"
    assert "candidate_plan_authorization_kind" in submission_imports
    assert "PROVIDER_ACTIVE_RUN_STATES" in submission_imports
    assert owns_atomic_reservation


def test_gateway_public_run_projection_owns_candidate_integrity_checks() -> None:
    service = gateway_module_tree("service.py")
    projection = gateway_module_tree("run_public_view.py")
    listing = gateway_module_tree("experiment_list.py")
    submission = gateway_module_tree("experiment_submission.py")

    service_imports = {
        alias.name for node in service.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    projection_imports = {
        alias.name for node in projection.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    projection_functions = {
        node.name for node in projection.body if isinstance(node, ast.FunctionDef)
    }
    assert "project_public_run" in service_imports
    assert not service_imports.intersection({
        "verify_candidate_receipt", "validate_candidate_gpu_success", "validate_result_binding",
    })
    assert "project_public_run" in projection_functions
    assert {
        "verify_candidate_receipt", "validate_candidate_gpu_success", "validate_result_binding",
    } <= projection_imports

    service_class = next(
        node for node in service.body
        if isinstance(node, ast.ClassDef) and node.name == "ExperimentService"
    )
    service_methods = {
        node.name: node for node in service_class.body
        if isinstance(node, ast.FunctionDef)
    }
    assert "public_run" in service_methods
    assert "_public_run" not in service_methods
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "project_public_run"
        for node in ast.walk(service_methods["public_run"])
    ) == 1

    assert not any(
        isinstance(node, ast.ImportFrom) and node.module == "run_public_view"
        for node in listing.body
    )
    list_function = next(
        node for node in listing.body
        if isinstance(node, ast.FunctionDef) and node.name == "list_experiments"
    )
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "public_run"
        for node in ast.walk(list_function)
    ) == 1
    submit_function = next(
        node for node in submission.body
        if isinstance(node, ast.FunctionDef) and node.name == "submit_experiment"
    )
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "public_run"
        for node in ast.walk(submit_function)
    ) == 2
