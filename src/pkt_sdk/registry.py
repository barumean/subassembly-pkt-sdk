"""Observed, deliberately narrow generation profile; no runtime certification."""
from copy import deepcopy

PROFILE = "sac-13.7-xaml-candidate"
VERSION = "13.7.145.0"

_RULES = {
    "CreatePoint": {
        "attrs": {"point": "PointNumber", "from_point": "FromPoint", "codes": "PointCodes"},
        "arguments": {"dx": "DeltaX1", "dy": "DeltaY1"},
        "positioning": "DeltaXAndDeltaY",
        "output": "point",
    },
    "CreateLink": {
        "attrs": {"link": "LinkNumber", "start_point": "StartPoint", "end_point": "EndPoint", "codes": "LinkCodes"},
        "arguments": {},
        "output": "link",
    },
    "CreateShape": {
        "attrs": {"shape": "ShapeNumber", "links": "Links", "codes": "ShapeCodes"},
        "arguments": {},
        "output": "shape",
    },
}


def registry():
    return {"profile_id": PROFILE, "cfg_version": VERSION, "units": ["m"],
            "default_side": "Right", "generation_enabled": False,
            "experimental_enabled": True, "host_verified": False,
            "model_schema": "0.1-linear", "activities": deepcopy(_RULES),
            "evidence": "Observed REF-01 specification and local REF-02 XAML samples; SDK restrictions are not vendor schema."}
