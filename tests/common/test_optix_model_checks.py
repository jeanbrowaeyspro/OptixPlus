"""Lecteur de projet : anomalies de structure, résolution des alias, pointeurs et indices."""

from __future__ import annotations

import pytest

from optixplus.common.optix import model
from optixplus.common.optix.model import OptixProject
from optix_mini import make_project

MODEL = """Name: Model
Type: FolderType
Children:
- Name: Speed
  Type: BaseDataVariableType
  DataType: Float
  Id: g=11111111111111111111111111111111
- Name: Recipes
  Type: BaseDataVariableType
  DataType: RecipeType
  Children:
  - Name: "0"
    Type: RecipeType
  - Name: "1"
    Type: RecipeType
- Name: Values
  Type: BaseDataVariableType
  DataType: Float
  ArrayDimensions: [5]
- Name: Equipment
  Type: BaseDataVariableType
  DataType: NodeId
  Value: "/Objects/Mini/Model/Motor"
- Name: Motor
  Type: FolderType
  Children:
  - Name: Current
    Type: BaseDataVariableType
    DataType: Float
- Name: MainWindow
  Supertype: BaseObjectType
"""

UI = """Name: UI
Type: FolderType
Children:
- Name: MainWindow
  Supertype: Window
  Children:
  - Name: Nav
    Type: BaseDataVariableType
    DataType: Int32
  - Name: Panel
    Type: Panel
    Children:
    - Name: Target
      Type: NodePointer
      DataType: NodeId
      Value: "/Objects/Mini/Model/Motor"
    - Name: Label1
      Type: Label
- Name: Speed
  Type: BaseDataVariableType
  DataType: Float
  Id: g=11111111111111111111111111111111
"""


@pytest.fixture
def project(tmp_path):
    folder = make_project(tmp_path, {"Model/Model.yaml": MODEL, "UI/UI.yaml": UI})
    return OptixProject(str(folder)).load()


def _origin(project: OptixProject) -> model.Node:
    return project.objects.children["Mini"].children["UI"].children["MainWindow"].children["Panel"].children["Label1"]


def test_duplicate_id_and_type_reported(project):
    codes = {(a.code, a.detail) for a in project.anomalies}
    assert (model.ANOMALY_DUPLICATE_ID, "g=11111111111111111111111111111111") in codes
    assert (model.ANOMALY_DUPLICATE_TYPE, "MainWindow") in codes


def test_missing_and_invalid_included_files_do_not_stop_loading(tmp_path):
    folder = make_project(
        tmp_path,
        {"Model/Model.yaml": MODEL, "UI/UI.yaml": "Name: UI\nType: [unclosed\n"},
        extra_includes=("Gone/Gone.yaml",),
        no_final_eol=("Model/Model.yaml",),
    )
    project = OptixProject(str(folder)).load()
    codes = {a.code for a in project.anomalies}
    assert {model.ANOMALY_MISSING_FILE, model.ANOMALY_INVALID_YAML, model.ANOMALY_NO_FINAL_EOL} <= codes
    # le reste du projet est chargé
    assert "Speed" in project.objects.children["Mini"].children["Model"].children
    missing = next(a for a in project.anomalies if a.code == model.ANOMALY_MISSING_FILE)
    assert missing.other.endswith("Mini.yaml:6")  # ligne de l'inclusion dans le YAML racine


def test_root_file_unreadable_still_raises(tmp_path):
    folder = make_project(tmp_path, {"Model/Model.yaml": MODEL})
    (folder / "Nodes" / "Mini.yaml").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(model.ProjectError):
        OptixProject(str(folder)).load()


def test_window_alias_resolved(project):
    node, code, _ = project.resolve("{Window}/Nav", _origin(project))
    assert code == "ok" and node.name == "Nav"


def test_project_alias_pointer_followed(project):
    node, code, _ = project.resolve("{Target}/Current", _origin(project))
    assert code == "ok" and node.name == "Current"
    # échec après un alias suivi : non vérifiable, jamais cassé
    assert project.resolve("{Target}/Nowhere", _origin(project))[1] == model.SKIP_ALIAS


def test_unknown_runtime_aliases_stay_unverifiable(project):
    for path in ("{Session}/ActualLanguage", "{Item}/Value", "{Unknown}/X"):
        assert project.resolve(path, _origin(project))[1] == model.SKIP_ALIAS


def test_fixed_pointer_followed_in_path(project):
    node, code, _ = project.resolve("/Objects/Mini/Model/Equipment/Current", _origin(project))
    assert code == "ok" and node.name == "Current"
    assert project.resolve("/Objects/Mini/Model/Equipment/Nowhere", _origin(project))[1] == model.SKIP_POINTER


def test_structure_array_index_out_of_range(project):
    origin = _origin(project)
    assert project.resolve("/Objects/Mini/Model/Recipes[1]", origin)[1] == "ok"
    node, code, detail = project.resolve("/Objects/Mini/Model/Recipes[4]", origin)
    assert node is None and code == model.REASON_INDEX and detail == "Recipes[4]"
    assert project.resolve("/Objects/Mini/Model/Recipes/7", origin)[1] == model.REASON_INDEX
    # tableau de scalaires : tolérance gardée
    assert project.resolve("/Objects/Mini/Model/Values[9]", origin)[1] == "ok"
