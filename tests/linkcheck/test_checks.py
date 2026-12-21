"""Contrôles du projet de Link Checker (onglet « Project checks ») et valeurs fixes de pointeur."""

from __future__ import annotations

from pathlib import Path

import pytest

from optixplus.common.optix import model
from optixplus.common.optix.model import OptixProject
from optixplus.modules.linkcheck.core import checks
from optixplus.modules.linkcheck.core.project import analyse, reason_label
from optix_mini import make_project
from support import wait_until

DRIVER = """Name: CommDrivers
Type: CommunicationDriversCategoryFolder
Children:
- Name: Driver
  Type: FolderType
  Children:
  - Name: Width
    Type: BaseDataVariableType
    DataType: Int32
  - Name: Cycle
    Type: BaseDataVariableType
    DataType: Duration
"""

MODEL = """Name: Model
Type: FolderType
Children:
- Name: Speed
  Type: BaseDataVariableType
  DataType: Float
- Name: Recipes
  Type: BaseDataVariableType
  DataType: RecipeType
  Children:
  - Name: "0"
    Type: RecipeType
- Name: GoodPointer
  Type: BaseDataVariableType
  DataType: NodeId
  Value: "/Objects/Mini/Model/Speed"
- Name: BadPointer
  Type: BaseDataVariableType
  DataType: NodeId
  Value: "/Objects/Mini/Model/Gone"
- Name: IndexPointer
  Type: BaseDataVariableType
  DataType: NodeId
  Value: "/Objects/Mini/Model/Recipes/3"
- Name: SystemPointer
  Type: BaseDataVariableType
  DataType: NodeId
  Value: "/Objects/CoreContext"
"""

UI = """Name: UI
Type: FolderType
Children:
- Name: Screen
  Type: Screen
  Children:
  - Name: Label1
    Type: Label
    Children:
    - Name: Text
      Type: BaseDataVariableType
      DataType: LocalizedText
      ModellingRule: Optional
      Children:
      - Name: StringFormatter1
        Type: StringFormatter
        Children:
        - Name: Format
          Type: BaseDataVariableType
          DataType: LocalizedText
          ModellingRule: Optional
          Value: {"LocaleId":"en-US","Text":"{0:00} / {1:n1} / {2:f2}"}
        - Name: ns=7;Source1
          Type: BaseDataVariableType
          DataType: BaseDataType
          Children:
          - Name: DynamicLink
            Type: DynamicLink
            DataType: NodePath
            Value: "/Objects/Mini/CommDrivers/Driver/Cycle"
    - Name: Width
      Type: BaseDataVariableType
      DataType: Size
      Children:
      - Name: ExpressionEvaluator1
        Type: ExpressionEvaluator
        Children:
        - Name: Expression
          Type: BaseDataVariableType
          DataType: String
          Value: "{0}*2.5/{1} + \\"1.5\\""
        - Name: ns=7;Source1
          Type: BaseDataVariableType
          DataType: BaseDataType
          Children:
          - Name: DynamicLink
            Type: DynamicLink
            DataType: NodePath
            Value: "/Objects/Mini/CommDrivers/Driver/Width"
    - Name: Height
      Type: BaseDataVariableType
      DataType: Size
      Children:
      - Name: ExpressionEvaluator1
        Type: ExpressionEvaluator
        Children:
        - Name: Expression
          Type: BaseDataVariableType
          DataType: String
          Value: "{0}*25/10/({1}+1/1000000)"
    - Name: Title
      Type: BaseDataVariableType
      DataType: LocalizedText
      Value: {"NamespaceIndex":12,"TextId":"Missing key"}
    - Name: Known
      Type: BaseDataVariableType
      DataType: LocalizedText
      Value: {"NamespaceIndex":12,"TextId":"Hello"}
    - Name: ModuleText
      Type: BaseDataVariableType
      DataType: LocalizedText
      Value: {"NamespaceIndex":9,"TextId":"Module text"}
  - Name: ClockLogic
    Type: NetLogic
  - Name: OrphanLogic
    Type: NetLogic
"""

TRANSLATIONS = """Name: Translations
Type: TranslationsCategoryFolder
Children:
- Name: TranslationTable
  Type: LocalizationDictionary
  DataType: String
  ValueRank: 2
  ArrayDimensions: [0,0]
  Value:
   {
    "Type": 12,
    "Dimensions": [4,3],
    "Body": [
     "","en-US","fr-FR",
     "Hello","Hello","Bonjour",
     "Bye","Bye","Au revoir"
    ]
   }
"""


@pytest.fixture
def folder(tmp_path) -> Path:
    folder = make_project(
        tmp_path,
        {
            "CommDrivers/CommDrivers.yaml": DRIVER,
            "Model/Model.yaml": MODEL,
            "UI/UI.yaml": UI,
            "Translations/Translations.yaml": TRANSLATIONS,
        },
        dependencies={7: "FTOptix.CoreBase", 9: "FTOptix.UI", 20: "FTOptix.DataLogger", 21: "FTOptix.WebUI"},
        namespace=12,
        no_final_eol=("Translations/Translations.yaml",),
    )
    netsolution = folder / "ProjectFiles" / "NetSolution"
    netsolution.mkdir(parents=True)
    (netsolution / "ClockLogic.cs").write_text("public class ClockLogic : BaseNetLogic\n{\n}\n", encoding="utf-8")
    return folder


@pytest.fixture
def issues(folder) -> list[checks.Issue]:
    return checks.run_checks(OptixProject(str(folder)).load())


def _codes(issues, code):
    return [i for i in issues if i.code == code]


def test_linked_property_with_modelling_rule(issues):
    found = _codes(issues, checks.LINKED_MODELLING_RULE)
    assert [i.path for i in found] == ["UI/Screen/Label1/Text"]


def test_custom_format_only(issues):
    assert [i.detail for i in _codes(issues, checks.CUSTOM_FORMAT)] == ["{0:00}"]


def test_duration_tag_with_numeric_format(issues):
    assert [i.detail for i in _codes(issues, checks.DURATION_FORMAT)] == ["{1:n1}"]


def test_decimal_constant_in_expression(issues):
    found = _codes(issues, checks.DECIMAL_EXPRESSION)
    assert [i.detail for i in found] == ["2.5"]  # la chaîne "1.5" et l'expression entière sont ignorées


def test_division_by_tag(issues):
    found = _codes(issues, checks.DIVISION_BY_TAG)
    assert [(i.path.rsplit("/", 3)[-3], i.detail) for i in found] == [("Width", "{1}")]


def test_translation_dimensions_and_missing_keys(issues):
    dims = _codes(issues, checks.TRANSLATION_DIMENSIONS)
    assert len(dims) == 1 and "3" in dims[0].detail
    assert [i.detail for i in _codes(issues, checks.MISSING_TEXT_ID)] == ["Missing key"]


def test_netlogic_without_class(issues):
    assert [i.detail for i in _codes(issues, checks.NETLOGIC_CLASS)] == ["OrphanLogic"]


def test_unused_module(issues):
    # WebUI n'a pas d'objet reconnaissable : jamais signalé
    assert [i.detail for i in _codes(issues, checks.UNUSED_MODULE)] == ["FTOptix.DataLogger"]
    assert all(i.severity == checks.WARNING for i in _codes(issues, checks.UNUSED_MODULE))


def test_structure_anomalies_become_issues(issues):
    found = _codes(issues, model.ANOMALY_NO_FINAL_EOL)
    assert len(found) == 1 and found[0].file.endswith("Translations.yaml")
    assert found[0].severity == checks.ERROR and found[0].category == "structure"


def test_labels_translated_for_every_code(issues):
    for issue in issues:
        assert checks.issue_label(issue) != issue.code


def test_fixed_pointer_values(folder):
    _project, broken, stats = analyse(str(folder))
    pointers = {b.prop: b for b in broken if b.pointer}
    assert set(pointers) == {"BadPointer", "IndexPointer"}  # GoodPointer trouvé, CoreContext interne
    assert pointers["BadPointer"].blocking and pointers["BadPointer"].reason == model.REASON_MISSING
    assert pointers["IndexPointer"].reason == model.REASON_INDEX
    assert "Studio" in reason_label(pointers["BadPointer"])
    assert stats.pointers == 1


@pytest.fixture
def checks_ui(controller, folder):
    window = controller.show_main_window()
    window.show_page("linkcheck")
    page = window.module("linkcheck").page
    page.open_project(str(folder))
    assert wait_until(lambda: not page.busy and page.project is not None, 30)
    return controller, page


def test_checks_tab_filled_and_rebuilt_in_place(checks_ui):
    controller, page = checks_ui
    assert page.issue_model.rowCount() == len(page.issues) > 0
    assert "(" + str(len(page.issues)) + ")" in page.tabs.tabText(1)
    page.tabs.setCurrentIndex(1)
    page.issue_filter.setCurrentIndex(3)  # format personnalisé
    assert page.issue_model.rowCount() == 1
    page.issue_table.selectRow(0)
    assert "{0:00}" in page.issue_detail.toPlainText()
    assert not page.act_manual.isEnabled()  # corrections : onglet des liens seulement
    controller.context.settings.general.language = "en"
    controller.change_language()
    new_page = controller.window.module("linkcheck").page
    assert new_page is not page
    assert new_page.tabs.currentIndex() == 1
    assert new_page.issue_filter.currentIndex() == 3
    assert [i.row() for i in new_page.issue_table.selectionModel().selectedRows()] == [0]
    assert new_page.tabs.tabText(0).startswith("Broken links")


def test_fixed_pointer_rows_cannot_be_removed(checks_ui):
    _controller, page = checks_ui
    page.filter.setCurrentIndex(5)  # pointeurs à valeur fixe
    assert page.model.rowCount() == 2
    page.table.selectRow(0)
    assert page.act_manual.isEnabled()
    assert not page.act_remove.isEnabled()
