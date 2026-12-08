# -*- coding: utf-8 -*-
"""
CameraFinder.py (anciennement FindByName.py)
Trouve les game objects dont le nom contient un texte.
Docke dans Buildozer par main.py (DOCKABLE = True ci-dessous).

  - Favoris (CSM, BHV, Rail...) : un clic preremplit la recherche et la lance ;
    un favori peut viser un dossier (path d'objet). Favoris modifiables.
  - Filtres : ignorer les dossiers Global, ne garder que ce qui est sous un
    dossier Camera / CAM.
  - Code couleur par composant, avec une legende qui filtre les lignes.
  - Clic sur une ligne : selection dans le Game Tree ; si l'objet a un script
    (GC_SCRIPT_CONTEXT), ouverture dans le Script Editor.
  - Recherche dans les scripts : pour chaque objet trouve, les scripts qui
    l'appellent (dock Find, mode references), avec la boite de script et son
    contexte, en lignes filles. Un clic ouvre le script sur cette boite.
  - Tri au clic sur les en-tetes de colonnes.

Parcours depuis game_tree.get_invisible_root_object(), qui suit le working
layer courant, ou depuis le dossier donne (get_game_object_by_path).
Fichier autonome : il ne depend d'aucun autre script.
"""

from __future__ import print_function

import json
import re
import sys
import traceback
import zlib

try:
    from PySide2.QtCore import QSettings, Qt, QTimer
    from PySide2.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPixmap
    from PySide2.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QButtonGroup,
        QCheckBox,
        QDialog,
        QDialogButtonBox,
        QFrame,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QMessageBox,
        QPushButton,
        QScrollArea,
        QTableWidget,
        QTableWidgetItem,
        QTreeWidget,
        QTreeWidgetItem,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    from PySide6.QtCore import QSettings, Qt, QTimer
    from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPixmap
    from PySide6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QButtonGroup,
        QCheckBox,
        QDialog,
        QDialogButtonBox,
        QFrame,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QMessageBox,
        QPushButton,
        QScrollArea,
        QTableWidget,
        QTableWidgetItem,
        QTreeWidget,
        QTreeWidgetItem,
        QVBoxLayout,
        QWidget,
    )

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_FAVORITES = [
    {"label": name, "text": name, "folder": ""}
    for name in (
        "CSM", "BHV", "Rail", "Shot", "RTO", "CTL", "Zone", "CamManager", "CameraController",
    )
]

SCRIPT_COMPONENT = "GC_SCRIPT_CONTEXT"
# Composants presents presque partout : affiches au survol, pas dans la colonne.
GENERIC_COMPONENTS = ("GC_NODE", "GC_ACTIVATION_CONFIG", "GC_VARIABLE_CONTAINER", SCRIPT_COMPONENT)

# Un segment de path est un dossier Global : "Global", "_Global", "LD_Global_01"...
GLOBAL_FOLDER_RE = re.compile(r"(^|[^a-z])global([^a-z]|$)")
# Un segment de path est un dossier camera : "Camera", "Cameras", "CAM", "LD_CAM_01"...
CAMERA_FOLDER_RE = re.compile(r"camera|(^|[^a-z])cams?([^a-z]|$)")

SETTINGS_ORG = "CameraFinder"
SETTINGS_APP = "Buildozer"
# Reglages de l'ancien nom du script, repris tant que les nouveaux n'existent pas.
LEGACY_SETTINGS_ORG = "FindByName"

# main.py ouvre ce script dans un dock de Buildozer.
DOCKABLE = True

# Recherche dans les scripts (dock Find de Buildozer, app.get_finder()).
MAX_SCRIPT_LOOKUPS = 50  # une requete par objet trouve : au-dela, on s'arrete
FINDER_TIMEOUT_MS = 60000
SCRIPTS_FILTER = "__scripts__"  # filtre de legende : objets appeles par un script

UUID_ROLE = Qt.UserRole
SCRIPT_ROLE = Qt.UserRole + 1
COMPONENTS_ROLE = Qt.UserRole + 2
USE_ROLE = Qt.UserRole + 3  # ligne fille : appel depuis un script (dict)
USES_COUNT_ROLE = Qt.UserRole + 4
PIN_ROLE = Qt.UserRole + 5
PARENT_UUID_ROLE = Qt.UserRole + 6

# ---------------------------------------------------------------------------
# Theme (seul endroit a modifier pour les couleurs, polices et tailles)
# ---------------------------------------------------------------------------

THEME = {
    "bg": "#171b20",
    "bg_top": "#20262e",
    "panel": "#1e242b",
    "panel_alt": "#222930",
    "raised": "#2a323c",
    "line": "#343e4a",
    "text": "#d9dfe6",
    "muted": "#8a96a4",
    "accent": "#3fb6a8",
    "accent_dim": "#24564f",
    "error": "#e5534b",
    "warning": "#d9a52b",
    "ok": "#57ab5a",
    "font_ui": '"Bahnschrift", "Segoe UI"',
    "font_mono": "Cascadia Mono",
    "font_mono_fallback": "Consolas",
    "font_size": 10,
    "title_size": 14,
    # Couleurs des composants : des donnees, pas de la decoration. Elles evitent
    # l'accent (#3fb6a8) et les couleurs de sens (erreur, avertissement, ok).
    "component_palette": [
        "#6fa8dc", "#f0a35e", "#b4a7d6", "#e895c4", "#d8c48a",
        "#76d1e6", "#b5d36b", "#f2a08a", "#9fb4c7", "#c99bd9",
    ],
}

# ---------------------------------------------------------------------------
# Textes (l'anglais est la reference ; LANGUAGE choisit la table)
# ---------------------------------------------------------------------------

LANGUAGE = "en"

TEXTS = {
    "en": {
        "title": "Camera Finder",
        "header": "CAMERA FINDER",
        "label_search": "Name contains",
        "placeholder_search": "Part of a name, e.g. CSM",
        "label_folder": "In folder",
        "placeholder_folder": "Object path, empty for the working layer",
        "folder_tip": "Path of a game object in the Game Tree: only what is under it is searched.",
        "case": "Match case",
        "search": "Search",
        "favorites": "Favorites",
        "edit_favorites": "Edit favorites",
        "edit_favorites_tip": "Add, rename, reorder or remove favorites, and give one a folder.",
        "fav_tip": "Search '{text}' in {scope}",
        "filter_global": "Skip Global folders",
        "filter_global_tip": "Leaves out everything under a folder whose name holds 'Global'.",
        "filter_camera": "Camera folders only",
        "filter_camera_tip": "Keeps only what sits under a folder named Camera(s) or CAM.",
        "open_script": "Open script on click",
        "open_script_tip": "A click on an object that has a script (GC_SCRIPT_CONTEXT) also "
        "opens it in the Script Editor.",
        "filter_scripts": "Search in scripts",
        "filter_scripts_tip": "For each object found, lists the scripts that call it: "
        "which object's script, which box, and in what context. Click a line to open "
        "the script on that box.",
        "legend_all": "All ({count})",
        "legend_tip": "Show only the objects with this component. Click again for all.",
        "legend_scripts": "Called from scripts ({count})",
        "legend_scripts_tip": "Show only the objects that at least one script calls.",
        "script_badge": "script",
        "cols": ["Game Object", "Components / Script box", "Called from scripts",
                 "UUID", "Path"],
        "uses": "{count} call(s)",
        "uses_none": "none",
        "use_name": "↳ {name}",
        "use_tip": "Called from the script of {name}\nBox: {box}\n{context}\n\n"
        "Click to open the script on this box.",
        "scripts_scan": "Scripts {index}/{total}: {name}",
        "scripts_result": " {uses} script call(s) for {objects} object(s).",
        "scripts_capped": " Scripts searched for the first {max} objects only: "
        "narrow the search to see the rest.",
        "scripts_unavailable": " Script search unavailable: the Find dock API "
        "(app.get_finder) is missing.",
        "scripts_errors": " Script search failed for {count} object(s): {error}",
        "stop": "Stop",
        "stopped": "Stopped.",
        "use_opened": "Opened the script of {name} on this box.",
        "use_open_fallback": "Box not found again; opened the script of {name}.",
        "use_open_failed": "Could not open the script of {name}: {error}",
        "empty": "Pick a favorite, or type part of a name and press Search.",
        "need_text": "Type part of a name first.",
        "scanning": "Scanning {count} : {name}",
        "result": "{found} object(s) for '{text}' in {scope}  ({scanned} scanned, "
        "{filtered} left out by the filters).",
        "none": "Nothing for '{text}' in {scope}.",
        "scope_layer": "working layer {name}",
        "scope_all": "the whole Game Tree",
        "no_tree": "game_tree is unavailable.\nOpen a Buildozer project and retry.",
        "folder_not_found": "Folder not found: {path}",
        "selected": "Selected: {name}",
        "select_failed": "Selection failed: {name}",
        "script_opened": "Selected {name}, script opened in the Script Editor.",
        "script_failed": "Selected {name}; script not opened: {error}",
        "no_script_api": "the Script Editor API is missing in this Buildozer",
        "close": "Close",
        "fav_dialog_title": "Edit favorites",
        "fav_cols": ["Label", "Search text", "Folder path (optional)"],
        "fav_add": "Add",
        "fav_add_current": "Add current search",
        "fav_remove": "Remove",
        "fav_up": "Up",
        "fav_down": "Down",
        "fav_reset": "Reset to defaults",
        "fav_table_tip": "Double click a cell to edit it. A favorite with a folder path "
        "searches only under that object.",
    },
    "fr": {
        "title": "Camera Finder",
        "header": "CAMERA FINDER",
        "label_search": "Le nom contient",
        "placeholder_search": "Une partie du nom, ex. CSM",
        "label_folder": "Dans le dossier",
        "placeholder_folder": "Path d'objet, vide pour le working layer",
        "folder_tip": "Path d'un game object du Game Tree : seul ce qui est dessous est cherche.",
        "case": "Respecter la casse",
        "search": "Chercher",
        "favorites": "Favoris",
        "edit_favorites": "Modifier les favoris",
        "edit_favorites_tip": "Ajouter, renommer, reordonner ou retirer des favoris, et leur "
        "donner un dossier.",
        "fav_tip": "Chercher '{text}' dans {scope}",
        "filter_global": "Ignorer les dossiers Global",
        "filter_global_tip": "Ecarte tout ce qui est sous un dossier dont le nom contient 'Global'.",
        "filter_camera": "Dossiers camera seulement",
        "filter_camera_tip": "Ne garde que ce qui est sous un dossier nomme Camera(s) ou CAM.",
        "open_script": "Ouvrir le script au clic",
        "open_script_tip": "Un clic sur un objet qui a un script (GC_SCRIPT_CONTEXT) l'ouvre "
        "aussi dans le Script Editor.",
        "filter_scripts": "Chercher dans les scripts",
        "filter_scripts_tip": "Pour chaque objet trouve, liste les scripts qui l'appellent : "
        "le script de quel objet, quelle boite, dans quel contexte. Un clic sur la ligne "
        "ouvre le script sur cette boite.",
        "legend_all": "Tous ({count})",
        "legend_tip": "N'afficher que les objets qui ont ce composant. Recliquer pour tout voir.",
        "legend_scripts": "Appeles par des scripts ({count})",
        "legend_scripts_tip": "N'afficher que les objets qu'au moins un script appelle.",
        "script_badge": "script",
        "cols": ["Game Object", "Composants / Boite de script", "Appele par des scripts",
                 "UUID", "Path"],
        "uses": "{count} appel(s)",
        "uses_none": "aucun",
        "use_name": "↳ {name}",
        "use_tip": "Appele par le script de {name}\nBoite : {box}\n{context}\n\n"
        "Cliquer pour ouvrir le script sur cette boite.",
        "scripts_scan": "Scripts {index}/{total} : {name}",
        "scripts_result": " {uses} appel(s) dans les scripts pour {objects} objet(s).",
        "scripts_capped": " Scripts cherches pour les {max} premiers objets seulement : "
        "affinez la recherche pour voir la suite.",
        "scripts_unavailable": " Recherche dans les scripts indisponible : l'API du dock "
        "Find (app.get_finder) manque.",
        "scripts_errors": " Recherche dans les scripts en echec pour {count} objet(s) : {error}",
        "stop": "Arreter",
        "stopped": "Arrete.",
        "use_opened": "Script de {name} ouvert sur cette boite.",
        "use_open_fallback": "Boite introuvable ; script de {name} ouvert.",
        "use_open_failed": "Impossible d'ouvrir le script de {name} : {error}",
        "empty": "Choisissez un favori, ou tapez une partie du nom puis Chercher.",
        "need_text": "Tapez d'abord une partie du nom.",
        "scanning": "Analyse {count} : {name}",
        "result": "{found} objet(s) pour '{text}' dans {scope}  ({scanned} analyses, "
        "{filtered} ecartes par les filtres).",
        "none": "Rien pour '{text}' dans {scope}.",
        "scope_layer": "le working layer {name}",
        "scope_all": "tout le Game Tree",
        "no_tree": "game_tree indisponible.\nOuvrez un projet Buildozer puis relancez.",
        "folder_not_found": "Dossier introuvable : {path}",
        "selected": "Selectionne : {name}",
        "select_failed": "Echec selection : {name}",
        "script_opened": "{name} selectionne, script ouvert dans le Script Editor.",
        "script_failed": "{name} selectionne ; script non ouvert : {error}",
        "no_script_api": "l'API du Script Editor manque dans ce Buildozer",
        "close": "Fermer",
        "fav_dialog_title": "Modifier les favoris",
        "fav_cols": ["Libelle", "Texte cherche", "Path du dossier (optionnel)"],
        "fav_add": "Ajouter",
        "fav_add_current": "Ajouter la recherche actuelle",
        "fav_remove": "Retirer",
        "fav_up": "Monter",
        "fav_down": "Descendre",
        "fav_reset": "Revenir aux favoris par defaut",
        "fav_table_tip": "Double-cliquez une case pour la modifier. Un favori avec un path "
        "de dossier ne cherche que sous cet objet.",
    },
}


def _t(key, **kwargs):
    table = TEXTS.get(LANGUAGE) or TEXTS["en"]
    text = table.get(key, TEXTS["en"].get(key, key))
    return text.format(**kwargs) if kwargs and isinstance(text, str) else text


# ---------------------------------------------------------------------------
# Acces Buildozer
# ---------------------------------------------------------------------------


def _resolve(name):
    main_mod = sys.modules.get("__main__")
    for candidate in (globals().get(name), getattr(main_mod, name, None)):
        if candidate is not None:
            return candidate
    if name == "buildozer":
        try:
            from buildozer_module import buildozer as bz
            return bz
        except Exception:
            return None
    return None


def _call(obj, method, default=""):
    try:
        value = getattr(obj, method)()
        return value if value is not None else default
    except Exception:
        return default


def _child_objects(node):
    """Game objects enfants (pas les composants), vus a travers le working layer."""
    for method in ("get_game_objects", "get_children"):
        getter = getattr(node, method, None)
        if callable(getter):
            try:
                return list(getter())
            except Exception:
                continue
    return []


def _clean_uuid(value):
    return str(value or "").strip().strip("{}").lower()


def _path_parts(path):
    return [part for part in str(path or "").replace("\\", "/").split("/") if part]


def _component_names(node):
    try:
        return [_call(c, "get_name") for c in node.get_components()]
    except Exception:
        return []


def _find_folder(game_tree, path):
    """Game object au path donne, avec ou sans '/' de tete. None si introuvable."""
    path = path.strip().replace("\\", "/")
    if not path:
        return None
    for candidate in (path, path.strip("/"), "/" + path.strip("/")):
        try:
            node = game_tree.get_game_object_by_path(candidate)
        except Exception:
            node = None
        if node is not None:
            return node
    return None


def _scope_text(folder):
    if folder:
        return folder
    bz = _resolve("buildozer")
    try:
        layer = bz.get_working_layer() if bz is not None else None
    except Exception:
        layer = None
    if layer is None:
        return _t("scope_all")
    return _t("scope_layer", name=_call(layer, "get_name", "?"))


def find_by_name(game_tree, text, match_case=False, root=None, skip_global=False,
                 camera_only=False, progress=None):
    """
    Retourne (objets trouves, nombre analyse, nombre ecarte par les filtres).
    skip_global : ne descend pas dans les dossiers Global (sous root).
    camera_only : ne garde que les objets dont un dossier parent est un dossier camera.
    """
    needle = text if match_case else text.lower()
    found = []
    scanned = 0
    filtered = 0
    start = root if root is not None else game_tree.get_invisible_root_object()
    stack = list(reversed(_child_objects(start)))
    while stack:
        node = stack.pop()
        scanned += 1
        name = _call(node, "get_name")
        if progress is not None and scanned % 200 == 0:
            progress(scanned, name)
        if skip_global and GLOBAL_FOLDER_RE.search(name.lower()):
            filtered += 1
            continue  # ni l'objet ni ce qui est dessous
        haystack = name if match_case else name.lower()
        if needle in haystack:
            parents = _path_parts(_call(node, "get_path"))[:-1]
            if camera_only and not any(CAMERA_FOLDER_RE.search(p.lower()) for p in parents):
                filtered += 1
            else:
                found.append(node)
        stack.extend(reversed(_child_objects(node)))
    found.sort(key=lambda n: _call(n, "get_path").lower())
    return found, scanned, filtered


def open_script(uuid):
    """Ouvre le script du game object dans le Script Editor. (ok, erreur)."""
    app = _resolve("app")
    getter = getattr(app, "get_script_editor", None)
    if not callable(getter):
        return False, _t("no_script_api")
    try:
        answer = getter().open_script(uuid=uuid)
    except Exception as exc:
        return False, str(exc)
    if isinstance(answer, dict) and answer.get("success") is False:
        return False, answer.get("error") or answer.get("message") or "?"
    return True, ""


# ---------------------------------------------------------------------------
# Recherche dans les scripts (dock Find)
# ---------------------------------------------------------------------------


def _answer(value):
    """Les methodes app repondent un dict."""
    return value if isinstance(value, dict) else {}


def _finder():
    app = _resolve("app")
    getter = getattr(app, "get_finder", None)
    if not callable(getter):
        return None
    try:
        return getter()
    except Exception:
        return None


def _error_text(answer):
    return "{} {}".format(answer.get("error", ""), answer.get("message", "")).strip() or "?"


def _use_key(use):
    return (use["uuid"], use["box"], use["context"])


def find_script_uses(uuid):
    """
    Scripts qui appellent le game object : (appels, erreur).
    Un appel : {name, box, context, uuid, path, row} ; name/uuid/path sont ceux
    de l'objet dont le script contient l'appel, box la boite, context son texte.
    appels vaut None si l'API Find est absente.
    """
    finder = _finder()
    if finder is None:
        return None, ""
    try:
        answer = _answer(
            finder.find(
                "references",
                text=None,
                uuids=[uuid],
                scope="project",
                options={"ref_type": "game_objects", "search_in": ["scripts"]},
                timeout_ms=FINDER_TIMEOUT_MS,
            )
        )
    except Exception as exc:
        return [], str(exc)
    if not answer or answer.get("success") is False:
        return [], _error_text(answer)
    uses, seen = [], set()
    for row in answer.get("results") or []:
        cells = row.get("cells") or []
        use = {
            "name": row.get("name") or (cells[0] if cells else "?"),
            "box": row.get("component") or "",
            "context": row.get("value") or row.get("match") or "",
            "uuid": _clean_uuid(row.get("game_object_uuid") or row.get("uuid")),
            "path": row.get("path") or "",
            "row": row.get("row"),
        }
        if _use_key(use) not in seen:
            seen.add(_use_key(use))
            uses.append(use)
    return uses, ""


def open_script_use(target_uuid, use):
    """
    Ouvre le script sur la boite de l'appel. Le dock Find ne garde que sa
    derniere recherche : on la refait pour cet objet, puis on active la ligne.
    Retourne (ok, repli utilise, erreur).
    """
    finder = _finder()
    if finder is not None:
        uses, _error = find_script_uses(target_uuid)
        match = next((u for u in uses or [] if _use_key(u) == _use_key(use)), None)
        if match is not None and match.get("row") is not None:
            try:
                answer = finder.activate_result(match["row"])
                if not isinstance(answer, dict) or answer.get("success") is not False:
                    return True, False, ""
            except Exception:
                pass
    # Repli : selection de l'objet qui porte le script, et ouverture du script.
    bz = _resolve("buildozer")
    try:
        if bz is not None:
            bz.select_game_objects_by_uuids([use["uuid"]])
    except Exception:
        pass
    ok, error = open_script(use["uuid"])
    return ok, True, error


# ---------------------------------------------------------------------------
# Reglages persistants
# ---------------------------------------------------------------------------


def _settings():
    return QSettings(SETTINGS_ORG, SETTINGS_APP)


def _raw_setting(key):
    """Valeur du reglage, ou celle de l'ancien nom FindByName s'il n'existe pas encore."""
    try:
        value = _settings().value(key, None)
        if value is None:
            value = QSettings(LEGACY_SETTINGS_ORG, SETTINGS_APP).value(key, None)
        return value
    except Exception:
        return None


def _load_json(key, default):
    try:
        raw = _raw_setting(key)
        return json.loads(raw) if raw else default
    except Exception:
        return default


def _save_json(key, value):
    try:
        _settings().setValue(key, json.dumps(value))
    except Exception:
        pass


def _load_bool(key, default):
    value = _raw_setting(key)
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).lower() in ("true", "1")


def _save_bool(key, value):
    try:
        _settings().setValue(key, bool(value))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Tri au clic sur les en-tetes
# ---------------------------------------------------------------------------

_NATURAL_RE = re.compile(r"(\d+)")


def _natural_key(text):
    """'Shot 10' apres 'Shot 9', sans tenir compte de la casse."""
    return [int(p) if p.isdigit() else p.lower() for p in _NATURAL_RE.split(text or "")]


class SortableItem(QTreeWidgetItem):
    def __lt__(self, other):
        tree = self.treeWidget()
        column = tree.sortColumn() if tree is not None else 0
        pin_self = self.data(0, PIN_ROLE) or 0
        pin_other = other.data(0, PIN_ROLE) or 0
        if pin_self != pin_other:
            ascending = tree is None or tree.header().sortIndicatorOrder() == Qt.AscendingOrder
            return (pin_self > pin_other) == ascending
        try:
            return _natural_key(self.text(column)) < _natural_key(other.text(column))
        except TypeError:
            return self.text(column).lower() < other.text(column).lower()


def _make_sortable(tree):
    """Clic sur un en-tete : tri par cette colonne, second clic : ordre inverse."""
    header = tree.header()
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(False)
    state = {"column": None, "order": Qt.AscendingOrder}

    def on_click(column):
        if state["column"] == column:
            state["order"] = (
                Qt.DescendingOrder if state["order"] == Qt.AscendingOrder else Qt.AscendingOrder
            )
        else:
            state["column"], state["order"] = column, Qt.AscendingOrder
        header.setSortIndicatorShown(True)
        header.setSortIndicator(column, state["order"])
        tree.sortItems(column, state["order"])

    header.sectionClicked.connect(on_click)
    tree._sort_state = state


def _resort(tree):
    state = getattr(tree, "_sort_state", None)
    if state and state["column"] is not None:
        tree.sortItems(state["column"], state["order"])


# ---------------------------------------------------------------------------
# Interface
# ---------------------------------------------------------------------------


def _build_stylesheet():
    return """
QDialog#cameraFinder, QDialog#favoritesDialog {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {bg_top}, stop:1 {bg});
    color: {text}; font-family: {font_ui}; font-size: {font_size}pt;
}}
QLabel, QCheckBox {{ color: {text}; background: transparent; }}
QLabel#headerTitle {{ font-size: {title_size}pt; font-weight: 600; letter-spacing: 2px; }}
QLabel#muted, QLabel#fieldLabel {{ color: {muted}; }}
QFrame#headerRule {{ background: {accent}; border: none; min-height: 2px; max-height: 2px; }}
QLineEdit {{
    background: {panel}; color: {text}; border: 1px solid {line};
    border-radius: 3px; padding: 5px 8px; selection-background-color: {accent_dim};
}}
QLineEdit:focus {{ border-color: {accent}; }}
QPushButton {{
    background: {raised}; color: {text}; border: 1px solid {line};
    border-radius: 3px; padding: 5px 12px;
}}
QPushButton:hover {{ border-color: {accent}; }}
QPushButton:pressed {{ background: {accent_dim}; }}
QPushButton:disabled {{ color: {muted}; }}
QPushButton#primary {{ background: {accent_dim}; border-color: {accent}; }}
QPushButton#chip {{
    background: {panel_alt}; border-radius: 11px; padding: 3px 11px;
}}
QPushButton#chipFolder {{
    background: {panel_alt}; border-radius: 11px; padding: 3px 11px; border-style: dashed;
}}
QPushButton#chip:hover, QPushButton#chipFolder:hover {{ border-color: {accent}; color: {accent}; }}
QPushButton#legend {{ background: {panel_alt}; border-radius: 3px; padding: 3px 9px; }}
QPushButton#legend:checked {{ background: {accent_dim}; border-color: {accent}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QTreeWidget, QTableWidget {{
    background: {panel}; alternate-background-color: {panel_alt}; color: {text};
    border: 1px solid {line}; selection-background-color: {accent_dim};
    selection-color: {text}; gridline-color: {line};
}}
QHeaderView::section {{
    background: {bg}; color: {muted}; border: none;
    border-right: 1px solid {line}; border-bottom: 1px solid {line}; padding: 4px 6px;
}}
QHeaderView::section:hover {{ color: {text}; }}
QToolTip {{ background: {raised}; color: {text}; border: 1px solid {accent}; padding: 4px; }}
""".format(**THEME)


def _hscroll(inner, height):
    """Bande horizontale qui defile quand elle deborde."""
    area = QScrollArea()
    area.setWidget(inner)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setFixedHeight(height)
    return area


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()


class FavoritesDialog(QDialog):
    """Tableau editable des favoris : libelle, texte cherche, dossier optionnel."""

    def __init__(self, favorites, current, parent=None):
        super(FavoritesDialog, self).__init__(parent)
        self.setObjectName("favoritesDialog")
        self.setWindowTitle(_t("fav_dialog_title"))
        self.setStyleSheet(_build_stylesheet())
        self.resize(720, 420)
        self._current = current

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)

        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(_t("fav_cols"))
        self._table.setToolTip(_t("fav_table_tip"))
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SingleSelection)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        self._table.setColumnWidth(0, 160)
        self._table.setColumnWidth(1, 180)
        for favorite in favorites:
            self._append(favorite)
        layout.addWidget(self._table, 1)

        row = QHBoxLayout()
        for key, slot in (
            ("fav_add", lambda: self._append({"label": "", "text": "", "folder": ""}, edit=True)),
            ("fav_add_current", lambda: self._append(dict(self._current), edit=False)),
            ("fav_remove", self._remove),
            ("fav_up", lambda: self._move(-1)),
            ("fav_down", lambda: self._move(1)),
        ):
            button = QPushButton(_t(key))
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch(1)
        reset = QPushButton(_t("fav_reset"))
        reset.clicked.connect(self._reset)
        row.addWidget(reset)
        layout.addLayout(row)

        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Ok).setObjectName("primary")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

    def _append(self, favorite, edit=False):
        row = self._table.rowCount()
        self._table.insertRow(row)
        for column, key in enumerate(("label", "text", "folder")):
            self._table.setItem(row, column, QTableWidgetItem(favorite.get(key) or ""))
        self._table.selectRow(row)
        if edit:
            self._table.editItem(self._table.item(row, 1))

    def _remove(self):
        row = self._table.currentRow()
        if row >= 0:
            self._table.removeRow(row)

    def _move(self, delta):
        row = self._table.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self._table.rowCount():
            return
        values = [self._row_values(row), self._row_values(target)]
        for r, vals in ((row, values[1]), (target, values[0])):
            for column, value in enumerate(vals):
                self._table.item(r, column).setText(value)
        self._table.selectRow(target)

    def _row_values(self, row):
        return [
            (self._table.item(row, c).text() if self._table.item(row, c) else "")
            for c in range(3)
        ]

    def _reset(self):
        self._table.setRowCount(0)
        for favorite in DEFAULT_FAVORITES:
            self._append(favorite)

    def favorites(self):
        result = []
        for row in range(self._table.rowCount()):
            label, text, folder = [v.strip() for v in self._row_values(row)]
            if text:
                result.append({"label": label or text, "text": text, "folder": folder})
        return result


class _Cancelled(Exception):
    """Recherche arretee par le bouton Arreter."""


class CameraFinderDialog(QDialog):
    def __init__(self, parent=None):
        super(CameraFinderDialog, self).__init__(parent)
        self.setObjectName("cameraFinder")
        self.setWindowTitle(_t("title"))
        self.resize(1080, 640)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMinMaxButtonsHint)
        self.setStyleSheet(_build_stylesheet())

        self._favorites = _load_json("favorites", None) or [dict(f) for f in DEFAULT_FAVORITES]
        self._colors = _load_json("component_colors", {})  # composant -> index de palette
        self._icons = {}
        self._legend_filter = None
        self._legend_counts = {}
        self._busy = False
        self._cancel = False
        self._mono = QFont(THEME["font_mono"])
        self._mono.setStyleHint(QFont.Monospace)
        if hasattr(self._mono, "setFamilies"):
            self._mono.setFamilies([THEME["font_mono"], THEME["font_mono_fallback"]])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        # En-tete
        header = QHBoxLayout()
        title = QLabel(_t("header"))
        title.setObjectName("headerTitle")
        header.addWidget(title)
        header.addStretch(1)
        self._scope_label = QLabel("")
        self._scope_label.setObjectName("muted")
        header.addWidget(self._scope_label)
        layout.addLayout(header)
        rule = QFrame()
        rule.setObjectName("headerRule")
        layout.addWidget(rule)

        # Recherche : texte, dossier, casse, bouton principal
        row = QHBoxLayout()
        label = QLabel(_t("label_search"))
        label.setObjectName("fieldLabel")
        row.addWidget(label)
        self._edit = QLineEdit()
        self._edit.setPlaceholderText(_t("placeholder_search"))
        self._edit.returnPressed.connect(self.search)
        row.addWidget(self._edit, 2)
        label = QLabel(_t("label_folder"))
        label.setObjectName("fieldLabel")
        row.addWidget(label)
        self._folder = QLineEdit()
        self._folder.setFont(self._mono)
        self._folder.setPlaceholderText(_t("placeholder_folder"))
        self._folder.setToolTip(_t("folder_tip"))
        self._folder.setClearButtonEnabled(True)
        self._folder.returnPressed.connect(self.search)
        row.addWidget(self._folder, 3)
        self._case = QCheckBox(_t("case"))
        row.addWidget(self._case)
        self._search_button = QPushButton(_t("search"))
        self._search_button.setObjectName("primary")
        self._search_button.setDefault(True)
        self._search_button.clicked.connect(self.search)
        row.addWidget(self._search_button)
        layout.addLayout(row)

        # Favoris
        fav_row = QHBoxLayout()
        label = QLabel(_t("favorites"))
        label.setObjectName("fieldLabel")
        fav_row.addWidget(label)
        self._fav_inner = QWidget()
        self._fav_layout = QHBoxLayout(self._fav_inner)
        self._fav_layout.setContentsMargins(0, 0, 0, 0)
        self._fav_layout.setSpacing(6)
        fav_row.addWidget(_hscroll(self._fav_inner, 40), 1)
        edit = QPushButton(_t("edit_favorites"))
        edit.setToolTip(_t("edit_favorites_tip"))
        edit.clicked.connect(self.edit_favorites)
        fav_row.addWidget(edit)
        layout.addLayout(fav_row)
        self._build_favorites()

        # Filtres
        filters = QHBoxLayout()
        self._skip_global = self._toggle(filters, "filter_global", "skip_global", False)
        self._camera_only = self._toggle(filters, "filter_camera", "camera_only", False)
        filters.addSpacing(18)
        self._open_script = self._toggle(filters, "open_script", "open_script", True)
        filters.addSpacing(18)
        self._search_scripts = self._toggle(filters, "filter_scripts", "search_scripts", True)
        filters.addStretch(1)
        layout.addLayout(filters)

        # Legende des composants (filtre les lignes)
        self._legend_inner = QWidget()
        self._legend_layout = QHBoxLayout(self._legend_inner)
        self._legend_layout.setContentsMargins(0, 0, 0, 0)
        self._legend_layout.setSpacing(6)
        self._legend_group = QButtonGroup(self)
        self._legend_group.setExclusive(True)
        layout.addWidget(_hscroll(self._legend_inner, 36))

        # Resultats
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(_t("cols"))
        self._tree.setAlternatingRowColors(True)
        self._tree.setRootIsDecorated(True)  # appels dans les scripts en lignes filles
        self._tree.setUniformRowHeights(True)
        self._tree.setSelectionMode(QAbstractItemView.SingleSelection)
        header = self._tree.header()
        for column in range(4):
            header.setSectionResizeMode(column, QHeaderView.Interactive)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        self._tree.setColumnWidth(0, 260)
        self._tree.setColumnWidth(1, 240)
        self._tree.setColumnWidth(2, 300)
        self._tree.setColumnWidth(3, 120)
        self._tree.itemClicked.connect(self._on_item_clicked)
        _make_sortable(self._tree)
        layout.addWidget(self._tree, 1)

        # Pied
        footer = QHBoxLayout()
        self._status = QLabel("")
        self._status.setObjectName("muted")
        footer.addWidget(self._status, 1)
        close_button = QPushButton(_t("close"))
        close_button.clicked.connect(self.close)
        footer.addWidget(close_button)
        layout.addLayout(footer)

        self._show_empty(_t("empty"))
        self._scope_label.setText(_scope_text(""))

    # -- Construction -------------------------------------------------------

    def _toggle(self, row, key, setting, default):
        box = QCheckBox(_t(key))
        box.setToolTip(_t(key + "_tip"))
        box.setChecked(_load_bool(setting, default))
        box.toggled.connect(lambda checked, s=setting: _save_bool(s, checked))
        row.addWidget(box)
        return box

    def _build_favorites(self):
        _clear_layout(self._fav_layout)
        for favorite in self._favorites:
            button = QPushButton(favorite.get("label") or favorite["text"])
            button.setObjectName("chipFolder" if favorite.get("folder") else "chip")
            button.setToolTip(
                _t("fav_tip", text=favorite["text"], scope=favorite.get("folder") or _scope_text(""))
            )
            button.clicked.connect(lambda checked=False, f=favorite: self.use_favorite(f))
            self._fav_layout.addWidget(button)
        self._fav_layout.addStretch(1)

    def _show_empty(self, text, color=None):
        self._tree.clear()
        item = SortableItem([text, "", "", "", ""])
        item.setFlags(Qt.ItemIsEnabled)
        item.setData(0, PIN_ROLE, 1)
        item.setForeground(0, QBrush(QColor(color or THEME["muted"])))
        self._tree.addTopLevelItem(item)
        self._tree.setFirstColumnSpanned(0, self._tree.rootIndex(), True)

    # -- Couleurs des composants -------------------------------------------

    def _color_of(self, component):
        palette = THEME["component_palette"]
        if component not in self._colors:
            # Premier vu, premiere couleur libre : pas de doublon sur les 10 premiers,
            # et la meme couleur d'une recherche a l'autre.
            self._colors[component] = len(self._colors) % len(palette)
            _save_json("component_colors", self._colors)
        return palette[self._colors[component] % len(palette)]

    def _dot(self, color):
        icon = self._icons.get(color)
        if icon is None:
            pixmap = QPixmap(12, 12)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(color))
            painter.drawEllipse(2, 2, 8, 8)
            painter.end()
            icon = self._icons[color] = QIcon(pixmap)
        return icon

    # -- Actions ------------------------------------------------------------

    def use_favorite(self, favorite):
        self._edit.setText(favorite["text"])
        self._folder.setText(favorite.get("folder") or "")
        self.search()

    def edit_favorites(self):
        current = {
            "label": self._edit.text().strip(),
            "text": self._edit.text().strip(),
            "folder": self._folder.text().strip(),
        }
        dialog = FavoritesDialog(self._favorites, current, self)
        execute = getattr(dialog, "exec_", None) or dialog.exec  # PySide2 / PySide6
        if execute() == QDialog.Accepted:
            self._favorites = dialog.favorites()
            _save_json("favorites", self._favorites)
            self._build_favorites()

    def _on_progress(self, count, name):
        self._status.setText(_t("scanning", count=count, name=name))
        QApplication.processEvents()
        if self._cancel:
            raise _Cancelled()

    def search(self):
        if self._busy:
            self._cancel = True  # le bouton sert alors d'Arreter
            return
        text = self._edit.text().strip()
        folder = self._folder.text().strip()
        if not text:
            self._status.setText(_t("need_text"))
            return
        game_tree = _resolve("game_tree")
        if game_tree is None:
            QMessageBox.warning(self, self.windowTitle(), _t("no_tree"))
            return
        scope = _scope_text(folder)
        self._scope_label.setText(scope)
        root = None
        if folder:
            root = _find_folder(game_tree, folder)
            if root is None:
                self._show_empty(_t("folder_not_found", path=folder), THEME["warning"])
                self._status.setText(_t("folder_not_found", path=folder))
                return

        self._busy = True
        self._cancel = False
        self._search_button.setText(_t("stop"))
        try:
            found, scanned, filtered = find_by_name(
                game_tree,
                text,
                match_case=self._case.isChecked(),
                root=root,
                skip_global=self._skip_global.isChecked(),
                camera_only=self._camera_only.isChecked(),
                progress=self._on_progress,
            )
            items = self._populate(found)
            if found:
                status = _t("result", found=len(found), text=text, scope=scope,
                            scanned=scanned, filtered=filtered)
                self._status.setText(status)
                if self._search_scripts.isChecked():
                    self._status.setText(status + self._search_script_uses(items))
            else:
                self._show_empty(_t("none", text=text, scope=scope))
                self._status.setText(_t("none", text=text, scope=scope))
        except _Cancelled:
            self._status.setText(self._status.text() + "  " + _t("stopped"))
        except Exception as exc:
            print(traceback.format_exc())
            QMessageBox.critical(self, self.windowTitle(), str(exc))
        finally:
            self._busy = False
            self._search_button.setText(_t("search"))

    def _search_script_uses(self, items):
        """Ajoute sous chaque objet les appels depuis les scripts. Texte de bilan."""
        if _finder() is None:
            return _t("scripts_unavailable")
        targets = items[:MAX_SCRIPT_LOOKUPS]
        total_uses, called, errors = 0, 0, []
        for index, item in enumerate(targets, 1):
            name = item.text(0)
            self._status.setText(_t("scripts_scan", index=index, total=len(targets), name=name))
            QApplication.processEvents()
            if self._cancel:
                raise _Cancelled()
            uses, error = find_script_uses(item.data(0, UUID_ROLE))
            if error:
                errors.append(error)
            self._add_uses(item, uses or [])
            total_uses += len(uses or [])
            called += 1 if uses else 0
        self._build_legend(self._legend_counts, len(items), called)
        note = _t("scripts_result", uses=total_uses, objects=called)
        if len(items) > MAX_SCRIPT_LOOKUPS:
            note += _t("scripts_capped", max=MAX_SCRIPT_LOOKUPS)
        if errors:
            note += _t("scripts_errors", count=len(errors), error=errors[0])
        return note

    def _add_uses(self, parent, uses):
        parent.setText(2, _t("uses", count=len(uses)) if uses else _t("uses_none"))
        parent.setForeground(2, QBrush(QColor(THEME["text" if uses else "muted"])))
        parent.setData(0, USES_COUNT_ROLE, len(uses))
        parent_uuid = parent.data(0, UUID_ROLE)
        for use in uses:
            child = SortableItem([
                _t("use_name", name=use["name"]), use["box"], use["context"],
                use["uuid"], use["path"],
            ])
            child.setData(0, USE_ROLE, use)
            child.setData(0, PARENT_UUID_ROLE, parent_uuid)
            child.setForeground(1, QBrush(QColor(THEME["muted"])))
            child.setFont(3, self._mono)
            child.setFont(4, self._mono)
            tip = _t("use_tip", name=use["name"], box=use["box"] or "?", context=use["context"])
            for column in range(5):
                child.setToolTip(column, tip)
            parent.addChild(child)
        parent.setExpanded(0 < len(uses) <= 5)

    def _populate(self, nodes):
        """Une ligne par objet. Retourne les lignes, dans l'ordre des objets."""
        self._tree.clear()
        counts = {}
        items = []
        for node in nodes:
            names = _component_names(node)
            specific = [n for n in names if n not in GENERIC_COMPONENTS]
            has_script = SCRIPT_COMPONENT in names
            for name in specific:
                counts[name] = counts.get(name, 0) + 1

            label = " · ".join(specific)
            if has_script:
                label = (label + "  [" + _t("script_badge") + "]").strip()
            uuid = _clean_uuid(_call(node, "get_uuid"))
            path = _call(node, "get_path")
            item = SortableItem([_call(node, "get_name"), label, "", uuid, path])
            item.setData(0, UUID_ROLE, uuid)
            item.setData(0, SCRIPT_ROLE, has_script)
            item.setData(0, COMPONENTS_ROLE, names)
            if specific:
                color = self._color_of(specific[0])
                item.setIcon(0, self._dot(color))
                item.setForeground(1, QBrush(QColor(color)))
            else:
                item.setForeground(1, QBrush(QColor(THEME["muted"])))
            item.setFont(3, self._mono)
            item.setFont(4, self._mono)
            item.setToolTip(1, "\n".join(names))
            item.setToolTip(4, path)
            self._tree.addTopLevelItem(item)
            items.append(item)
        _resort(self._tree)
        self._legend_counts = counts
        self._build_legend(counts, len(nodes))
        return items

    def _build_legend(self, counts, total, called=None):
        for button in self._legend_group.buttons():
            self._legend_group.removeButton(button)
        _clear_layout(self._legend_layout)
        self._legend_filter = None
        if not total:
            self._legend_layout.addStretch(1)
            return
        all_button = QPushButton(_t("legend_all", count=total))
        all_button.setObjectName("legend")
        all_button.setCheckable(True)
        all_button.setChecked(True)
        all_button.clicked.connect(lambda: self._apply_legend(None))
        self._legend_group.addButton(all_button)
        self._legend_layout.addWidget(all_button)
        if called:
            button = QPushButton(_t("legend_scripts", count=called))
            button.setObjectName("legend")
            button.setCheckable(True)
            button.setToolTip(_t("legend_scripts_tip"))
            button.clicked.connect(lambda checked=False: self._apply_legend(SCRIPTS_FILTER))
            self._legend_group.addButton(button)
            self._legend_layout.addWidget(button)
        for name in sorted(counts, key=lambda n: (-counts[n], n)):
            button = QPushButton("{}  {}".format(name, counts[name]))
            button.setObjectName("legend")
            button.setCheckable(True)
            button.setIcon(self._dot(self._color_of(name)))
            button.setToolTip(_t("legend_tip"))
            button.clicked.connect(lambda checked=False, n=name: self._apply_legend(n))
            self._legend_group.addButton(button)
            self._legend_layout.addWidget(button)
        self._legend_layout.addStretch(1)

    def _apply_legend(self, component):
        self._legend_filter = component
        for index in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(index)
            if component == SCRIPTS_FILTER:
                item.setHidden(not item.data(0, USES_COUNT_ROLE))
                continue
            names = item.data(0, COMPONENTS_ROLE) or []
            item.setHidden(component is not None and component not in names)

    def _open_use(self, item):
        """Ligne fille : ouvre le script qui appelle l'objet, sur la boite."""
        use = item.data(0, USE_ROLE)
        if self._busy or not isinstance(use, dict):
            return
        self._busy = True
        try:
            ok, fallback, error = open_script_use(item.data(0, PARENT_UUID_ROLE), use)
        finally:
            self._busy = False
        if not ok:
            key = "use_open_failed"
        else:
            key = "use_open_fallback" if fallback else "use_opened"
        self._status.setText(_t(key, name=use.get("name", "?"), error=error))

    def _on_item_clicked(self, item, column=0):
        if item is not None and item.data(0, USE_ROLE) is not None:
            self._open_use(item)
            return
        uuid = item.data(0, UUID_ROLE) if item is not None else None
        if not uuid:
            return
        name = item.text(0)
        bz = _resolve("buildozer")
        selected = False
        if bz is not None:
            try:
                bz.select_game_objects_by_uuids([uuid])
                selected = True
            except Exception as exc:
                print("[CameraFinder] Selection impossible: {}".format(exc))
        if not selected:
            self._status.setText(_t("select_failed", name=name))
            return
        if self._open_script.isChecked() and item.data(0, SCRIPT_ROLE):
            ok, error = open_script(uuid)
            key = "script_opened" if ok else "script_failed"
            self._status.setText(_t(key, name=name, error=error))
        else:
            self._status.setText(_t("selected", name=name))


def run():
    existing = getattr(run, "_dialog", None)
    if existing is not None:
        try:
            if existing.isVisible():
                existing.raise_()
                existing.activateWindow()
                return existing
        except Exception:
            pass
    parent = None
    bz = _resolve("buildozer")
    if bz is not None:
        try:
            parent = bz.get_main_window()
        except Exception:
            parent = None
    dialog = CameraFinderDialog(parent)
    dialog.setAttribute(Qt.WA_DeleteOnClose, True)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    run._dialog = dialog
    return dialog


if __name__ == "__main__":
    run()
