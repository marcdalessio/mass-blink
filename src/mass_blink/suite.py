"""Independent improvement and preservation checks for multiple rendered views."""

import json
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from .artifacts import write_compare_artifacts, write_json
from .engine import compare, evaluate_gate
from .evidence import write_gate_evidence
from .modes import MODES


_COMPARE_DEFAULTS = {"mode": "pixel", "tolerance": 5, "top": 12}
_IMPROVE_DEFAULTS = {"min_improvement": 0.00001, "max_local_regression": 0.02,
                     "max_local_worsening": 0.02, "target_score": None}
_PRESERVE_DEFAULTS = {"max_score": 0.0001, "max_patch_score": 0.02, "max_local_worsening": 0.02}
_DEFAULTS = {**_COMPARE_DEFAULTS, **_IMPROVE_DEFAULTS, **_PRESERVE_DEFAULTS}
_VIEW_KEYS = {"id", "role", "reference", "before", "after", "mask", "ignore", *_DEFAULTS}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r} in suite manifest.")
        result[key] = value
    return result


def _check_keys(value, keys, label):
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object.")
    unknown = value.keys() - keys
    if unknown:
        raise ValueError(f"Unknown {label} keys: {', '.join(sorted(unknown))}.")


def _validate_settings(settings, label):
    for key, value in settings.items():
        if key == "mode":
            if value not in (*MODES, "colour"):
                raise ValueError(f"{label}.mode must be a supported comparison mode.")
        elif key == "top":
            if type(value) is not int or value < 1:
                raise ValueError(f"{label}.top must be a positive integer.")
        else:
            if key in ("max_local_worsening", "target_score") and value is None:
                continue
            valid = type(value) in (int, float)
            if key == "tolerance":
                if not valid or not 0 <= value < 255:
                    raise ValueError(f"{label}.tolerance must be in [0, 255).")
            elif not valid or not 0 <= value <= 1:
                raise ValueError(f"{label}.{key} must be in [0, 1].")


def _input_path(value, directory, label):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError(f"{label} must be a nonempty file path.")
    path = directory / value
    if not path.is_file():
        raise ValueError(f"{label} is not a file: {path}.")
    return path


def _ignore_boxes(value, label):
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list of rectangles.")
    for box in value:
        if (not isinstance(box, list) or len(box) != 4
                or any(type(coordinate) is not int for coordinate in box)
                or min(box[:2]) < 0 or min(box[2:]) <= 0):
            raise ValueError(f"{label} rectangles must be [x, y, width, height] in pixels.")
    return value


def _load_manifest(manifest_path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    _check_keys(manifest, {"schema_version", "defaults", "views"}, "manifest")
    if type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
        raise ValueError("Suite manifest schema_version must be 1.")
    defaults = manifest.get("defaults", {})
    _check_keys(defaults, _DEFAULTS.keys(), "defaults")
    _validate_settings(defaults, "defaults")
    if not isinstance(manifest.get("views"), list) or not manifest["views"]:
        raise ValueError("Suite manifest views must be a nonempty list.")

    views = []
    seen = set()
    for index, view in enumerate(manifest["views"], 1):
        label = f"view {index}"
        _check_keys(view, _VIEW_KEYS, label)
        view_id = view.get("id")
        if not isinstance(view_id, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", view_id) is None:
            raise ValueError(f"{label}.id must contain only letters, digits, hyphens, and underscores, starting with a letter or digit.")
        if view_id.casefold() in seen:
            raise ValueError(f"Duplicate view id {view_id!r} (IDs are case-insensitive).")
        seen.add(view_id.casefold())
        role = view.get("role")
        if role not in ("improve", "preserve"):
            raise ValueError(f"{label}.role must be improve or preserve.")
        role_defaults = _IMPROVE_DEFAULTS if role == "improve" else _PRESERVE_DEFAULTS
        irrelevant = (view.keys() & _DEFAULTS.keys()) - (_COMPARE_DEFAULTS.keys() | role_defaults.keys())
        if role == "preserve" and "reference" in view:
            irrelevant.add("reference")
        if irrelevant:
            raise ValueError(f"{label} ({role}) cannot specify {', '.join(sorted(irrelevant))}.")
        options = {key: value for key, value in view.items() if key in _DEFAULTS}
        _validate_settings(options, label)
        settings = {**_DEFAULTS, **defaults, **options}
        files = {key: _input_path(view.get(key), manifest_path.parent, f"{label}.{key}")
                 for key in ("before", "after", *(["reference"] if role == "improve" else []))}
        files.setdefault("reference", files["before"])
        compare_options = {key: settings[key] for key in _COMPARE_DEFAULTS}
        if "mask" in view:
            compare_options["mask"] = _input_path(view["mask"], manifest_path.parent, f"{label}.mask")
        compare_options["ignore"] = _ignore_boxes(view.get("ignore", []), f"{label}.ignore")
        views.append({"id": view_id, "role": role, **files, "compare_options": compare_options,
                      "limits": {key: settings[key] for key in role_defaults}})
    return views


def _preserve_report(before, after, limits):
    # Reuse gate localization for signed evidence while applying the
    # preservation ceilings independently of the improvement requirement.
    evidence = evaluate_gate(before, after, min_improvement=0, max_local_regression=1,
                             max_local_worsening=limits["max_local_worsening"])
    checks = {
        "global_score": after.metrics["score"] <= limits["max_score"],
        "worst_patch": after.metrics["worst_patch"] <= limits["max_patch_score"],
        **{key: evidence["checks"][key] for key in ("local_worsening_limit", "micro_worsening_limit")
           if key in evidence["checks"]},
    }
    accepted = all(checks.values())
    status = "preserved" if accepted else "needs_review"
    reasons = []
    if not checks["global_score"]:
        reasons.append("The preserved view exceeds its global score ceiling.")
        status = "rejected"
    if not checks["worst_patch"]:
        reasons.append("The preserved view exceeds its worst patch ceiling.")
        status = "rejected"
    if not checks["local_worsening_limit"]:
        reasons.append("The preserved view exceeds its dense local worsening limit. Review the edit.")
    if not checks.get("micro_worsening_limit", True):
        reasons.append("The preserved view exceeds its micro worsening limit. Review the edit.")
    if accepted:
        reasons.append("The preserved view meets both score ceilings and its local safety checks.")
    return {
        "schema_version": 1,
        "mode": after.settings["mode"],
        "accepted": accepted,
        "status": status,
        "reasons": reasons,
        "checks": checks,
        "limits": limits,
        "score_before": before.metrics["score"],
        "score_after": after.metrics["score"],
        "worst_patch_score": after.metrics["worst_patch"],
        **{key: evidence[key] for key in ("gains", "worsenings", "eligible_worst_worsening",
                                          "worst_local_worsening", "worst_dense_local_worsening",
                                          "worst_eligible_local_worsening", "worst_eligible_dense_local_worsening",
                                          "worst_micro_worsening", "micro_worst_worsening")},
    }


def _view_result(view, directory, prefix, animate):
    before = compare(view["reference"], view["before"], **view["compare_options"])
    after = compare(view["reference"], view["after"], **view["compare_options"])
    if view["role"] == "improve":
        report = evaluate_gate(before, after, **view["limits"])
        report_name = "gate.json"
    else:
        report = _preserve_report(before, after, view["limits"])
        report_name = "preserve.json"

    write_compare_artifacts(before, directory / "before", animate)
    write_compare_artifacts(after, directory / "after", animate)
    report["artifacts"] = {"before": "before/report.json", "after": "after/report.json"}
    report["evidence"] = write_gate_evidence(before, after, report, directory)
    write_json(directory / report_name, report)

    status = report["status"]
    accepted = report["accepted"]
    reasons = report["reasons"]
    waived_checks = []
    if view["role"] == "improve" and status == "unchanged":
        accepted = all(value for key, value in report["checks"].items() if key != "global_improvement")
        status = "unchanged" if accepted else "rejected"
        if accepted:
            reasons = ["The view is unchanged and meets its safety checks and score ceiling."]
            if not report["checks"]["global_improvement"]:
                waived_checks.append("global_improvement")
    elif status == "improved" and report["improvement"] <= 0:
        accepted = False
        status = "stalled"
        reasons = ["The view changed without improving its global score."]

    return {
        "id": view["id"],
        "role": view["role"],
        "mode": report["mode"],
        "score_before": report["score_before"],
        "score_after": report["score_after"],
        "accepted": accepted,
        "status": status,
        "reasons": reasons,
        "checks": report["checks"],
        "waived_checks": waived_checks,
        "limits": report["limits"],
        **({"target_reached": report["target_reached"], "improvement": report["improvement"]}
           if view["role"] == "improve" else {"worst_patch_score": report["worst_patch_score"]}),
        "artifacts": {
            "report": (prefix / report_name).as_posix(),
            **{name: (prefix / path).as_posix() for name, path in report["artifacts"].items()},
        },
        "evidence": {key: [{**item, "path": (prefix / item["path"]).as_posix()} for item in items]
                     for key, items in report["evidence"].items()},
    }


def _suite_status(results):
    for status in ("rejected", "needs_review", "stalled"):
        if any(view["status"] == status for view in results):
            return status
    improving = [view for view in results if view["role"] == "improve"]
    if not improving:
        return "preserved"
    if any(view["status"] == "finished" for view in improving):
        return "finished" if all(view["target_reached"] for view in improving) else "improved"
    if any(view["status"] == "improved" for view in improving):
        return "improved"
    return "stalled"


def _write_latest(out, report):
    with tempfile.NamedTemporaryFile(prefix=".suite-", suffix=".json", dir=out, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        write_json(temporary, report)
        temporary.replace(out / "suite.json")
    finally:
        temporary.unlink(missing_ok=True)


def run_suite(manifest_path: Path, out: Path, *, animate=False) -> dict:
    """Evaluate each view in a v1 manifest, publishing an immutable run of artifacts."""
    views = _load_manifest(manifest_path)
    runs = out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    run_id = uuid4().hex
    prefix = Path("runs") / run_id
    with tempfile.TemporaryDirectory(prefix=f".{run_id}-", dir=runs) as staging:
        staging_path = Path(staging)
        results = [_view_result(view, staging_path / view["id"], prefix / view["id"], animate)
                   for view in views]
        status = _suite_status(results)
        accepted = status in ("improved", "finished", "preserved")
        report = {"schema_version": 1, "run_id": run_id, "accepted": accepted,
                  "status": status, "views": results}
        staging_path.rename(out / prefix)
    _write_latest(out, report)
    return report
