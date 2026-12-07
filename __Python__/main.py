# -*- coding: utf-8 -*-
"""
Point d'entree utilisateur Buildozer (__Python__/main.py).

Ajoute un menu "Scripts" (menubar + toolbar). Nettoie explicitement ces
widgets Python avant la destruction C++ de MAIN_WINDOW pour eviter le crash
Shiboken/python39 (Access violation dans QObjectPrivate::deleteChildren).

Docks : les scripts de DOCKED_SCRIPTS (ou qui declarent DOCKABLE = True)
s'ouvrent dans un dock de Buildozer. Les docks ouverts a la fermeture sont
rouverts au demarrage suivant, a leur place.
"""

from __future__ import print_function

import os
import sys
import traceback

try:
    from PySide2.QtCore import (
        SIGNAL,
        SLOT,
        QEvent,
        QMetaObject,
        QObject,
        QSettings,
        Qt,
        QTimer,
        Signal,
    )
    from PySide2.QtGui import QCursor
    from PySide2.QtWidgets import (
        QAction,
        QApplication,
        QDockWidget,
        QFrame,
        QLabel,
        QMainWindow,
        QMessageBox,
        QMenu,
        QScrollArea,
        QTabBar,
        QTabWidget,
        QToolBar,
        QToolButton,
        QWidget,
    )
except ImportError:
    from PySide6.QtCore import (
        SIGNAL,
        SLOT,
        QEvent,
        QMetaObject,
        QObject,
        QSettings,
        Qt,
        QTimer,
        Signal,
    )
    from PySide6.QtGui import QAction, QCursor
    from PySide6.QtWidgets import (
        QApplication,
        QDockWidget,
        QFrame,
        QLabel,
        QMainWindow,
        QMessageBox,
        QMenu,
        QScrollArea,
        QTabBar,
        QTabWidget,
        QToolBar,
        QToolButton,
        QWidget,
    )

try:
    import shiboken2 as shiboken
except ImportError:
    try:
        import shiboken6 as shiboken
    except ImportError:
        shiboken = None

MENU_TITLE = "Scripts"
MENU_OBJECT_NAME = "pythonUserScriptsMenu"
TOOLBAR_OBJECT_NAME = "pythonUserScriptsToolBar"
TOOLBUTTON_OBJECT_NAME = "pythonUserScriptsToolButton"

# Docks : la fenetre que renvoie run() est placee dans un dock de Buildozer.
# Un script est docke s'il est dans cette liste ou s'il declare DOCKABLE = True.
DOCKED_SCRIPTS = ("CameraScripts", "CameraFinder")
DOCK_OBJECT_PREFIX = "pythonScriptDock_"
DOCK_DEFAULT_AREA = Qt.RightDockWidgetArea
DOCK_SETTINGS = ("BuildozerScripts", "Docks")  # QSettings : docks ouverts et leur place
DOCK_RESTORE_DELAY_MS = 1500  # laisse Buildozer finir son propre restoreState
# Taille minimale du dock : petite, pour qu'il rentre dans n'importe quelle zone
# ou a cote d'un autre panneau (Qt refuse le depot si le contenu ne tient pas).
# Le contenu garde sa taille et defile dans le dock s'il manque de place.
DOCK_MIN_SIZE = (160, 120)

# References module-level: evite GC premature et permet un cleanup propre.
_STATE = {
    "scripts_dir": None,
    "menu": None,
    "toolbar": None,
    "tool_button": None,
    "tool_menu": None,
    "cleanup_connected": False,
    "cleaned": False,
    "docks": {},  # nom du script -> QDockWidget
    "docks_restored": False,
    "escape_filter": None,
    "dock_menu_filter": None,
    "dock_system_logged": False,
    "pages": {},  # nom du script -> zone defilante qui porte la fenetre du script
    "tabbed": {},  # nom du script -> QTabWidget de Buildozer ou il est en onglet
    "close_filter": None,
    "closing_tabs": {},  # onglets retires a la fermeture de Buildozer
    "ads_api": None,  # _AdsApi, ou False si ADS est indisponible
    "ads": {},  # nom du script -> panneau ADS (ads::CDockWidget)
    "ads_content": {},  # nom du script -> fenetre du script dans ce panneau
    "ads_placeholder": {},  # nom du script -> contenu de remplacement (outil ferme)
    "ads_open": [],  # panneaux ADS ouverts a la fermeture
    "ads_saved": False,
}
SCROLL_OBJECT_NAME = "pythonScriptDockScroll"


def _is_valid(obj):
    if obj is None:
        return False
    if shiboken is not None:
        try:
            return bool(shiboken.isValid(obj))
        except Exception:
            return False
    return True


def _resolve_scripts_dir():
    candidates = []
    try:
        if "__file__" in globals() and globals()["__file__"]:
            candidates.append(os.path.dirname(os.path.abspath(globals()["__file__"])))
    except Exception:
        pass
    try:
        filename = sys._getframe().f_code.co_filename
        if filename and filename not in ("<string>", "<stdin>", "<console>"):
            candidates.append(os.path.dirname(os.path.abspath(filename)))
    except Exception:
        pass
    home = os.path.expanduser("~")
    candidates.extend(
        [
            os.path.join(home, "Documents", "Buildozer", "__Python__"),
            os.path.join(home, "OneDrive", "Documents", "Buildozer", "__Python__"),
        ]
    )
    for path in candidates:
        if path and os.path.isdir(path):
            return os.path.normpath(path)
    return os.path.normpath(candidates[0]) if candidates else os.getcwd()


def _log(message):
    text = "[Scripts] {}".format(message)
    print(text)
    try:
        flush = getattr(sys.stdout, "flush", None)
        if callable(flush):
            flush()
    except Exception:
        pass


def _resolve_attr(name):
    main_mod = sys.modules.get("__main__")
    for scope in (globals(), vars(main_mod) if main_mod else {}):
        if name in scope and scope[name] is not None:
            return scope[name]
    if name == "buildozer":
        try:
            from buildozer_module import buildozer as bz
            return bz
        except Exception:
            return None
    return None


def _get_main_window():
    bz = _resolve_attr("buildozer")
    if bz is not None:
        try:
            mw = bz.get_main_window()
            if mw is not None and _is_valid(mw):
                return mw
        except Exception as exc:
            _log("buildozer.get_main_window() a echoue: {}".format(exc))

    app_api = _resolve_attr("app")
    if app_api is not None:
        try:
            mw = app_api.get_main_window()
            if mw is not None and _is_valid(mw):
                return mw
        except Exception:
            pass

    qapp = QApplication.instance()
    if qapp is None:
        return None

    mw = qapp.activeWindow()
    if mw is not None and hasattr(mw, "menuBar") and _is_valid(mw):
        return mw

    for widget in qapp.topLevelWidgets():
        if not _is_valid(widget):
            continue
        if widget.__class__.__name__ == "MAIN_WINDOW" or (
            hasattr(widget, "menuBar") and hasattr(widget, "addToolBar")
        ):
            return widget
    return None


def _scripts_dir():
    if not _STATE["scripts_dir"]:
        _STATE["scripts_dir"] = _resolve_scripts_dir()
    return _STATE["scripts_dir"]


def _list_scripts():
    scripts = []
    folder = _scripts_dir()
    if not os.path.isdir(folder):
        _log("Dossier introuvable: {}".format(folder))
        return scripts
    try:
        names = os.listdir(folder)
    except Exception as exc:
        _log("Impossible de lister {}: {}".format(folder, exc))
        return scripts
    for name in sorted(names):
        if not name.lower().endswith(".py"):
            continue
        if name.lower() == "main.py":
            continue
        if name.startswith("_"):
            continue
        full = os.path.join(folder, name)
        if os.path.isfile(full):
            scripts.append(name)
    return scripts


def _run_script(script_name):
    path = os.path.join(_scripts_dir(), script_name)
    if not os.path.isfile(path):
        QMessageBox.warning(None, MENU_TITLE, "Script introuvable:\n{}".format(path))
        return

    module_name = os.path.splitext(script_name)[0]

    # Dock deja ouvert (meme ferme avec sa croix) : on le remontre, sans relancer.
    if _show_existing_dock(module_name):
        return

    namespace = {
        "__name__": module_name,
        "__file__": path,
        "__builtins__": __builtins__,
    }
    for key in ("buildozer", "game_tree", "app"):
        value = _resolve_attr(key)
        if value is not None:
            namespace[key] = value

    try:
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
        exec(compile(source, path, "exec"), namespace)
        run_fn = namespace.get("run")
        if callable(run_fn):
            result = run_fn()
            dockable = module_name in DOCKED_SCRIPTS or bool(namespace.get("DOCKABLE"))
            if dockable and isinstance(result, QWidget):
                _dock_widget(module_name, result)
    except Exception as exc:
        print(traceback.format_exc())
        QMessageBox.critical(
            None,
            MENU_TITLE,
            "Erreur dans {}:\n{}\n\nVoir la console Python.".format(script_name, exc),
        )


# ---------------------------------------------------------------------------
# Docks des scripts
# ---------------------------------------------------------------------------


class _EscapeFilter(QObject):
    """Echap dans une fenetre dockee ne la ferme pas (QDialog.reject l'aurait fait)."""

    def eventFilter(self, watched, event):
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            return True
        return False


def _dock_settings():
    return QSettings(*DOCK_SETTINGS)


def _enum_int(value):
    try:
        return int(value)
    except Exception:
        return int(getattr(value, "value", 0))


def _settings_list(settings, key):
    value = settings.value(key, [])
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    return [str(v) for v in value]


def _set_dock_open(name, is_open):
    try:
        settings = _dock_settings()
        names = [n for n in _settings_list(settings, "open") if n != name]
        if is_open:
            names.append(name)
        settings.setValue("open", names)
    except Exception as exc:
        _log("Reglages dock: {}".format(exc))


def _find_dock(name):
    dock = _STATE["docks"].get(name)
    if dock is not None and _is_valid(dock):
        return dock
    main_window = _get_main_window()
    if main_window is None:
        return None
    # main.py relance : le dock cree par l'instance precedente est encore la.
    for child in main_window.findChildren(QDockWidget):
        if _is_valid(child) and child.objectName() == DOCK_OBJECT_PREFIX + name:
            _STATE["docks"][name] = child
            return child
    return None


def _page(name):
    """La zone defilante qui porte la fenetre du script (dans le dock ou en onglet)."""
    page = _STATE["pages"].get(name)
    if page is not None and _is_valid(page):
        return page
    dock = _find_dock(name)
    content = dock.widget() if dock is not None else None
    if isinstance(content, QScrollArea) and _is_valid(content):
        _STATE["pages"][name] = content
        return content
    return None


def _tab_host(name):
    """Le QTabWidget de Buildozer qui porte le script en onglet, s'il y est encore."""
    host = _STATE["tabbed"].get(name)
    page = _page(name)
    if host is None or page is None or not _is_valid(host):
        _STATE["tabbed"].pop(name, None)
        return None
    if host.indexOf(page) < 0:
        # Onglet ferme par Buildozer (sa croix) : le script n'y est plus.
        _STATE["tabbed"].pop(name, None)
        return None
    return host


def _show_existing_dock(name):
    if _ads_show_existing(name):
        return True
    page = _page(name)
    content = page.widget() if page is not None else None
    if content is None or not _is_valid(content):
        return False
    host = _tab_host(name)
    if host is not None:
        host.setCurrentWidget(page)
        _set_dock_open(name, True)
        return True
    dock = _find_dock(name)
    if dock is None:
        return False
    if dock.widget() is not page:
        dock.setWidget(page)  # revient de l'onglet ferme dans son propre dock
    page.show()
    dock.show()
    dock.raise_()
    _set_dock_open(name, True)
    return True


def _apply_saved_place(main_window, dock, name):
    """Remet le dock la ou il etait : etat de Buildozer, sinon nos reglages."""
    try:
        # Buildozer a restaure sa disposition avant que le dock existe :
        # restoreDockWidget lui rend la place qu'il avait dans cet etat.
        if main_window.restoreDockWidget(dock):
            return
    except Exception:
        pass
    settings = _dock_settings()
    area = settings.value(name + "/area", None)
    if area is not None:
        try:
            main_window.addDockWidget(Qt.DockWidgetArea(int(area)), dock)
        except Exception:
            pass
    if str(settings.value(name + "/floating", "false")).lower() == "true":
        dock.setFloating(True)
        geometry = settings.value(name + "/geometry", None)
        if geometry is not None:
            dock.restoreGeometry(geometry)


def _save_dock_places():
    """Note les docks ouverts et leur place (appele avant la fermeture)."""
    main_window = _get_main_window()
    try:
        settings = _dock_settings()
        open_names = []
        for name, dock in list(_STATE["docks"].items()):
            if not _is_valid(dock):
                continue
            host = _tab_host(name) or _STATE["closing_tabs"].get(name)
            if host is not None and not _is_valid(host):
                host = None
            if host is not None or not dock.isHidden():
                open_names.append(name)
            # En onglet : on note les onglets voisins pour retrouver ce panneau.
            settings.setValue(name + "/mode", "tab" if host is not None else "dock")
            if host is not None:
                settings.setValue(name + "/tab_host", _host_labels(host, _page(name)))
            if main_window is not None and _is_valid(main_window):
                settings.setValue(
                    name + "/area", _enum_int(main_window.dockWidgetArea(dock))
                )
            settings.setValue(name + "/floating", bool(dock.isFloating()))
            settings.setValue(name + "/geometry", dock.saveGeometry())
        open_names.extend(n for n in _STATE["ads_open"] if n not in open_names)
        settings.setValue("open", open_names)
    except Exception as exc:
        _log("Sauvegarde des docks: {}".format(exc))


def _on_dock_widget_destroyed(name):
    """La fenetre du script s'est fermee (son bouton Fermer) : le dock part avec."""
    if _STATE["cleaned"]:
        return
    host = _tab_host(name)
    page = _STATE["pages"].pop(name, None)
    _STATE["tabbed"].pop(name, None)
    if page is not None and _is_valid(page):
        try:
            if host is not None:
                host.removeTab(host.indexOf(page))  # pas d'onglet vide qui reste
            page.hide()
            page.deleteLater()
        except Exception:
            pass
    dock = _STATE["docks"].pop(name, None)
    _set_dock_open(name, False)
    if dock is not None and _is_valid(dock):
        main_window = _get_main_window()
        try:
            if main_window is not None:
                main_window.removeDockWidget(dock)
            dock.hide()
            dock.deleteLater()
        except Exception:
            pass


def _enable_free_docking(main_window):
    """Autorise les docks imbriques (cote a cote dans une zone) et en onglets."""
    try:
        options = main_window.dockOptions()
        options |= QMainWindow.AllowNestedDocks
        options |= QMainWindow.AllowTabbedDocks
        options |= QMainWindow.AnimatedDocks
        main_window.setDockOptions(options)
    except Exception as exc:
        _log("Options de dock: {}".format(exc))


def _log_dock_system(main_window):
    """Une fois : dit dans la console quel systeme de docks Buildozer utilise."""
    if _STATE["dock_system_logged"]:
        return
    _STATE["dock_system_logged"] = True
    try:
        native = [
            d.windowTitle() or d.objectName()
            for d in main_window.findChildren(QDockWidget)
            if not d.objectName().startswith(DOCK_OBJECT_PREFIX)
        ]
        other = sorted(
            {
                type(w).__name__
                for w in main_window.findChildren(QWidget)
                if "dock" in type(w).__name__.lower()
                and not isinstance(w, QDockWidget)
            }
        )
        _log("Docks Qt natifs de Buildozer: {}".format(len(native)))
        if other:
            # Ex. CDockManager / CDockWidget (Qt Advanced Docking System) : les
            # panneaux de Buildozer ne sont alors pas des QDockWidget.
            _log("Autres classes de dock: {}".format(", ".join(other)))
    except Exception as exc:
        _log("Inspection des docks: {}".format(exc))


def _other_docks(main_window, dock):
    """Les autres docks visibles de la fenetre (Buildozer et scripts)."""
    result = []
    for other in main_window.findChildren(QDockWidget):
        if other is dock or not _is_valid(other) or other.isHidden():
            continue
        if other.parent() is not main_window:
            continue
        title = other.windowTitle() or other.objectName()
        if title:
            result.append((title, other))
    result.sort(key=lambda item: item[0].lower())
    return result


def _dock_name(dock):
    return dock.objectName()[len(DOCK_OBJECT_PREFIX):]


def _is_ours(widget):
    """Vrai pour nos docks, nos pages et tout ce qu'ils contiennent."""
    while widget is not None:
        object_name = widget.objectName()
        if object_name.startswith(DOCK_OBJECT_PREFIX) or object_name == SCROLL_OBJECT_NAME:
            return True
        widget = widget.parentWidget()
    return False


def _host_labels(host, skip=None):
    return [
        host.tabText(i)
        for i in range(host.count())
        if host.widget(i) is not skip and host.tabText(i)
    ]


def _tab_hosts(main_window):
    """Les groupes d'onglets de Buildozer (ex. Checkpoints Launcher | Resource Browser)."""
    hosts = []
    for host in main_window.findChildren(QTabWidget):
        if not _is_valid(host) or not host.isVisible() or _is_ours(host):
            continue
        # Seulement un groupe d'onglets qui EST un panneau (dans un QDockWidget).
        # Buildozer utilise ADS : ses panneaux ne sont pas des QTabWidget, et les
        # QTabWidget trouves sont des onglets internes (ex. User Components).
        if _parent_of_type(host, QDockWidget) is None:
            continue
        labels = _host_labels(host)
        if labels:
            hosts.append((labels, host))
    # Les panneaux de premier niveau (dans un dock) d'abord, puis par nom.
    hosts.sort(
        key=lambda item: (
            _parent_of_type(item[1], QDockWidget) is None,
            item[0][0].lower(),
        )
    )
    return hosts


def _parent_of_type(widget, cls):
    widget = widget.parentWidget() if widget is not None else None
    while widget is not None and not isinstance(widget, cls):
        widget = widget.parentWidget()
    return widget


def _find_saved_host(main_window, saved_labels):
    """Retrouve le groupe d'onglets qui partage le plus d'onglets avec celui note."""
    saved = set(saved_labels)
    best, best_score = None, 0
    for labels, host in _tab_hosts(main_window):
        score = len(saved & set(labels))
        if score > best_score:
            best, best_score = host, score
    return best


def _take_out_of_tab(name):
    """Sort le script de son onglet Buildozer et le remet dans son propre dock."""
    host = _tab_host(name)
    page = _page(name)
    _STATE["tabbed"].pop(name, None)
    if host is None or page is None:
        return
    try:
        host.removeTab(host.indexOf(page))
        dock = _find_dock(name)
        if dock is not None:
            dock.setWidget(page)
            page.show()
    except Exception as exc:
        _log("Sortie de l'onglet: {}".format(exc))


def _move_to_tab(name, host):
    """Met le script en onglet dans un panneau de Buildozer."""
    page = _page(name)
    dock = _find_dock(name)
    if page is None or host is None or not _is_valid(host):
        return
    _take_out_of_tab(name)
    try:
        title = dock.windowTitle() if dock is not None else name
        index = host.addTab(page, title)  # reparente la page : le dock se vide
        host.setTabToolTip(index, "Script Python {} (Scripts > Placer les docks)".format(name))
        page.show()
        host.setCurrentIndex(index)
        if dock is not None:
            dock.hide()
        _STATE["tabbed"][name] = host
        _set_dock_open(name, True)
    except Exception as exc:
        _log("Mise en onglet: {}".format(exc))


def _place_dock(dock, area=None, tab_with=None, floating=False):
    main_window = _get_main_window()
    if main_window is None or not _is_valid(dock):
        return
    _take_out_of_tab(_dock_name(dock))
    try:
        if floating:
            dock.setFloating(True)
        elif tab_with is not None and _is_valid(tab_with):
            dock.setFloating(False)
            if tab_with.isFloating():
                tab_with.setFloating(False)
            main_window.tabifyDockWidget(tab_with, dock)
        elif area is not None:
            dock.setFloating(False)
            main_window.addDockWidget(area, dock)
        dock.show()
        dock.raise_()
    except Exception as exc:
        _log("Placement du dock: {}".format(exc))


def _build_place_menu(menu, dock):
    """Remplit un menu de placement : onglet avec un autre panneau, zone, flottant."""
    main_window = _get_main_window()
    if main_window is None:
        return
    name = _dock_name(dock)

    # Onglet dans un panneau de Buildozer (ex. a cote de Checkpoints Launcher).
    panel_menu = menu.addMenu("Ajouter en onglet dans le panneau")
    current = _tab_host(name)
    hosts = _tab_hosts(main_window)
    if not hosts:
        empty = panel_menu.addAction("(aucun panneau a onglets visible)")
        empty.setEnabled(False)
    for labels, host in hosts:
        text = " | ".join(labels[:3]) + (" ..." if len(labels) > 3 else "")
        action = panel_menu.addAction(text)
        action.setCheckable(True)
        action.setChecked(host is current)
        action.triggered.connect(
            lambda checked=False, h=host: _move_to_tab(name, h)
        )
    if current is not None:
        back = menu.addAction("Remettre dans son propre dock")
        back.triggered.connect(lambda checked=False: _place_dock(dock))
    menu.addSeparator()

    tab_menu = menu.addMenu("Mettre en onglet avec le dock")
    others = _other_docks(main_window, dock)
    if not others:
        empty = tab_menu.addAction("(aucun autre panneau Qt visible)")
        empty.setEnabled(False)
    for title, other in others:
        action = tab_menu.addAction(title)
        action.triggered.connect(
            lambda checked=False, o=other: _place_dock(dock, tab_with=o)
        )
    menu.addSeparator()
    for label, area in (
        ("Docker a gauche", Qt.LeftDockWidgetArea),
        ("Docker a droite", Qt.RightDockWidgetArea),
        ("Docker en haut", Qt.TopDockWidgetArea),
        ("Docker en bas", Qt.BottomDockWidgetArea),
    ):
        action = menu.addAction(label)
        action.triggered.connect(
            lambda checked=False, a=area: _place_dock(dock, area=a)
        )
    menu.addSeparator()
    action = menu.addAction("Fenetre flottante")
    action.triggered.connect(lambda checked=False: _place_dock(dock, floating=True))


def _fill_docks_menu(menu):
    menu.clear()
    open_docks = [
        (name, dock)
        for name, dock in sorted(_STATE["docks"].items())
        if _is_valid(dock) and (not dock.isHidden() or _tab_host(name) is not None)
    ]
    if not open_docks:
        text = "(aucun dock de script ouvert)"
        if _STATE["ads"]:
            text = "Panneaux Buildozer : glisse leur onglet pour les placer"
        empty = menu.addAction(text)
        empty.setEnabled(False)
        return
    for name, dock in open_docks:
        _build_place_menu(menu.addMenu(name), dock)


class _DockMenuFilter(QObject):
    """Clic droit sur la barre de titre d'un dock de script : menu de placement."""

    def eventFilter(self, watched, event):
        if event.type() != QEvent.ContextMenu or not isinstance(watched, QDockWidget):
            return False
        content = watched.widget()
        if content is not None and event.pos().y() >= content.geometry().top():
            return False  # clic droit dans le contenu : on laisse l'outil gerer
        menu = QMenu(watched)
        _build_place_menu(menu, watched)
        run_menu = getattr(menu, "exec_", None) or getattr(menu, "exec")
        run_menu(QCursor.pos())
        return True


def _class_name(obj):
    try:
        return "{} ({})".format(obj.metaObject().className(), type(obj).__name__)
    except Exception:
        return type(obj).__name__


def _ancestors(widget, depth=4):
    names = []
    widget = widget.parentWidget()
    while widget is not None and len(names) < depth:
        names.append(widget.metaObject().className())
        widget = widget.parentWidget()
    return " < ".join(names)


def _dump_panels():
    """Ecrit dans la console comment sont faits les panneaux de Buildozer."""
    main_window = _get_main_window()
    if main_window is None:
        _log("Diagnostic : fenetre principale introuvable")
        return
    _log("=== Diagnostic des panneaux ===")
    _log("Fenetre principale : {}".format(_class_name(main_window)))
    for dock in main_window.findChildren(QDockWidget):
        title_bar = dock.titleBarWidget()
        content = dock.widget()
        _log(
            "Dock {} titre='{}' objectName='{}' visible={} flottant={} zone={} "
            "barre_titre={} contenu={}".format(
                _class_name(dock),
                dock.windowTitle(),
                dock.objectName(),
                dock.isVisible(),
                dock.isFloating(),
                _enum_int(main_window.dockWidgetArea(dock)),
                _class_name(title_bar) if title_bar is not None else None,
                _class_name(content) if content is not None else None,
            )
        )
    for host in main_window.findChildren(QTabWidget):
        if _is_ours(host):
            continue
        _log(
            "Onglets {} objectName='{}' visible={} onglets={} parents={}".format(
                _class_name(host),
                host.objectName(),
                host.isVisible(),
                _host_labels(host),
                _ancestors(host),
            )
        )
    for bar in main_window.findChildren(QTabBar):
        if _is_ours(bar) or isinstance(bar.parentWidget(), QTabWidget):
            continue
        _log(
            "Barre d'onglets seule {} onglets={} parents={}".format(
                _class_name(bar),
                [bar.tabText(i) for i in range(bar.count())],
                _ancestors(bar),
            )
        )
    keywords = ("dock", "panel", "window", "layout", "tab", "widget", "view")
    for key in ("buildozer", "app"):
        api = _resolve_attr(key)
        if api is None:
            continue
        names = [n for n in dir(api) if not n.startswith("_") and any(k in n.lower() for k in keywords)]
        _log("API {} : {}".format(key, ", ".join(names) or "(rien)"))
    _dump_ads(main_window)
    _dump_app_dock_api()
    _dump_ads_exports()
    _log("=== Fin du diagnostic ===")


def _meta_methods(obj):
    """Slots / methodes invocables propres a la classe C++ (appelables depuis Python)."""
    kinds = {0: "method", 1: "signal", 2: "slot", 3: "ctor"}
    result = []
    try:
        meta = obj.metaObject()
        while meta is not None and meta.className().startswith("ads::"):
            for i in range(meta.methodOffset(), meta.methodCount()):
                method = meta.method(i)
                try:
                    signature = bytes(method.methodSignature().data()).decode()
                except Exception:
                    signature = str(method.methodSignature())
                kind = kinds.get(_enum_int(method.methodType()), "?")
                if kind != "signal":
                    result.append("{} {}".format(kind, signature))
            meta = meta.superClass()
    except Exception as exc:
        result.append("erreur: {}".format(exc))
    return result


def _dump_ads(main_window):
    """Panneaux ADS (Qt Advanced Docking System) : classes, panneaux, methodes."""
    samples = {}
    counts = {}
    widgets = list(main_window.findChildren(QWidget))
    qapp = QApplication.instance()
    if qapp is not None:
        widgets.extend(qapp.topLevelWidgets())  # panneaux ADS flottants
    for widget in widgets:
        try:
            class_name = widget.metaObject().className()
        except Exception:
            continue
        if not class_name.startswith("ads::"):
            continue
        counts[class_name] = counts.get(class_name, 0) + 1
        samples.setdefault(class_name, widget)
        if class_name == "ads::CDockWidget":
            _log(
                "  ADS panneau titre='{}' objectName='{}' visible={} parents={}".format(
                    widget.windowTitle(), widget.objectName(), widget.isVisible(),
                    _ancestors(widget, 3),
                )
            )
    _log("Classes ADS : {}".format(
        ", ".join("{} x{}".format(k, v) for k, v in sorted(counts.items())) or "(aucune)"
    ))
    for class_name in ("ads::CDockManager", "ads::CDockWidget", "ads::CDockAreaWidget"):
        widget = samples.get(class_name)
        if widget is not None:
            _log("Methodes Qt de {} : {}".format(class_name, "; ".join(_meta_methods(widget))))
            try:
                _log("  proprietes dynamiques : {}".format(
                    [bytes(p).decode() for p in widget.dynamicPropertyNames()]
                ))
            except Exception:
                pass


def _dump_app_dock_api():
    app_api = _resolve_attr("app")
    if app_api is None:
        return
    for name in (
        "get_ui_dock_layout_snapshot", "set_dock_visible", "resize_dock",
        "get_active_widget_info", "get_active_window_info",
    ):
        fn = getattr(app_api, name, None)
        if fn is None:
            continue
        doc = (getattr(fn, "__doc__", "") or "").strip().replace("\n", " ")
        _log("app.{} : {}".format(name, doc[:400] or "(pas de doc)"))
    try:
        snapshot = app_api.get_ui_dock_layout_snapshot()
        _log("app.get_ui_dock_layout_snapshot() = {}".format(repr(snapshot)[:3000]))
    except Exception as exc:
        _log("get_ui_dock_layout_snapshot() a echoue : {}".format(exc))


def _loaded_modules():
    import ctypes
    from ctypes import wintypes

    psapi = ctypes.WinDLL("psapi")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.EnumProcessModules.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    modules = (wintypes.HMODULE * 4096)()
    needed = wintypes.DWORD()
    psapi.EnumProcessModules(
        kernel32.GetCurrentProcess(), modules, ctypes.sizeof(modules), ctypes.byref(needed)
    )
    paths = []
    for i in range(needed.value // ctypes.sizeof(wintypes.HMODULE)):
        buffer = ctypes.create_unicode_buffer(1024)
        kernel32.GetModuleFileNameW(modules[i], buffer, 1024)
        paths.append(buffer.value)
    return paths


def _pe_exports(path):
    """Noms exportes d'une DLL/EXE (lecture du fichier, rien n'est execute)."""
    import struct

    with open(path, "rb") as handle:
        data = handle.read()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    section_count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    magic = struct.unpack_from("<H", data, pe + 24)[0]
    directories = pe + 24 + (112 if magic == 0x20B else 96)
    export_rva = struct.unpack_from("<I", data, directories)[0]
    if not export_rva:
        return []
    sections = [
        struct.unpack_from("<IIII", data, pe + 24 + optional_size + i * 40 + 8)
        for i in range(section_count)
    ]

    def offset(rva):
        for virtual_size, virtual_address, raw_size, raw_pointer in sections:
            if virtual_address <= rva < virtual_address + max(virtual_size, raw_size):
                return rva - virtual_address + raw_pointer
        return None

    directory = offset(export_rva)
    name_count = struct.unpack_from("<I", data, directory + 24)[0]
    names_table = offset(struct.unpack_from("<I", data, directory + 32)[0])
    names = []
    for i in range(name_count):
        start = offset(struct.unpack_from("<I", data, names_table + 4 * i)[0])
        end = data.index(b"\0", start)
        names.append(data[start:end].decode("ascii", "replace"))
    return names


def _dump_ads_exports():
    """Ou vit ADS (DLL ou exe) et quelles fonctions C++ il exporte."""
    try:
        paths = _loaded_modules()
    except Exception as exc:
        _log("Modules charges : {}".format(exc))
        return
    exe = paths[0] if paths else ""
    candidates = [p for p in paths if "dock" in os.path.basename(p).lower()]
    _log("Exe : {} | modules 'dock' : {}".format(exe, candidates or "(aucun)"))
    wanted = (
        "??0CDockWidget@ads@@", "?setWidget@CDockWidget@ads@@",
        "?addDockWidget", "?addDockWidgetTab", "?addDockWidgetFloating",
        "?dockManager@CDockWidget@ads@@", "?dockAreaWidget@CDockWidget@ads@@",
        "?findDockWidget@CDockManager@ads@@", "?setFeature@CDockWidget@ads@@",
    )
    for path in candidates + [exe]:
        try:
            exports = _pe_exports(path)
        except Exception as exc:
            _log("Exports de {} : {}".format(path, exc))
            continue
        ads_exports = [n for n in exports if "@ads@@" in n]
        _log("{} : {} exports, dont {} ADS".format(
            os.path.basename(path), len(exports), len(ads_exports)
        ))
        for name in ads_exports:
            if name.startswith(wanted):
                _log("  " + name)


# ---------------------------------------------------------------------------
# Panneaux ADS : les panneaux de Buildozer sont des ads::CDockWidget (Qt
# Advanced Docking System, qtadvanceddocking-qt5.dll). ADS n'a pas de binding
# Python : on appelle ses fonctions C++ exportees avec ctypes. Le panneau cree
# est un vrai panneau Buildozer : glisser-deposer, onglets, epingle, flottant.
# ---------------------------------------------------------------------------

ADS_DLL_HINT = "qtadvanceddocking"
ADS_AREA_BOTTOM = 0x08  # ads::BottomDockWidgetArea
ADS_FORCE_SCROLL_AREA = 1  # ads::CDockWidget::ForceScrollArea : le panneau peut etre petit
# Premier placement : en onglet avec ces panneaux (le premier ouvert).
ADS_DEFAULT_TAB_WITH = ("dockWidgetExpandedScenes", "dockWidgetGameObjects")
ADS_DOCK_ALLOC_BYTES = 1024  # sizeof(ads::CDockWidget) ~ 56 ; large marge

# Noms decores MSVC (x64) des fonctions ADS utilisees (lus dans la DLL).
_ADS_SYMBOLS = {
    "create": "?createDockWidget@CDockManager@ads@@QEAAPEAVCDockWidget@2@AEBVQString@@PEAVQWidget@@@Z",
    "ctor": "??0CDockWidget@ads@@QEAA@AEBVQString@@PEAVQWidget@@@Z",
    "set_widget": "?setWidget@CDockWidget@ads@@QEAAXPEAVQWidget@@W4eInsertMode@12@@Z",
    "dock_manager": "?dockManager@CDockWidget@ads@@QEBAPEAVCDockManager@2@XZ",
    "dock_area": "?dockAreaWidget@CDockWidget@ads@@QEBAPEAVCDockAreaWidget@2@XZ",
    "add": "?addDockWidget@CDockManager@ads@@QEAAPEAVCDockAreaWidget@2@W4DockWidgetArea@2@PEAVCDockWidget@2@PEAV32@H@Z",
    "add_tab_to_area": "?addDockWidgetTabToArea@CDockManager@ads@@QEAAPEAVCDockAreaWidget@2@PEAVCDockWidget@2@PEAV32@H@Z",
    "add_floating": "?addDockWidgetFloating@CDockManager@ads@@QEAAPEAVCFloatingDockContainer@2@PEAVCDockWidget@2@@Z",
}
# Construction d'un QString C++ (titre du panneau), par ordre de preference.
_QSTRING_SYMBOLS = (
    ("?fromUtf16@QString@@SA?AV1@PEBGH@Z", "utf16"),
    ("?fromUtf8_helper@QString@@CA?AV1@PEBDH@Z", "utf8"),
    ("?fromLatin1_helper@QString@@CA?AV1@PEBDH@Z", "latin1"),
)


class _AdsApi(object):
    """Appels ctypes vers la DLL ADS de Buildozer."""

    def __init__(self):
        import ctypes

        self.ctypes = ctypes
        self.keep = []  # QString C++ passes a ADS : jamais liberes (quelques octets)
        paths = _loaded_modules()
        ads_path = next(
            (p for p in paths if ADS_DLL_HINT in os.path.basename(p).lower()), None
        )
        core_path = next(
            (p for p in paths if os.path.basename(p).lower() in ("qt5core.dll", "qt6core.dll")),
            None,
        )
        if ads_path is None or core_path is None:
            raise RuntimeError("DLL ADS ou QtCore introuvable")
        ads_exports = set(_pe_exports(ads_path))
        core_exports = set(_pe_exports(core_path))
        ads_dll = ctypes.CDLL(ads_path)
        core_dll = ctypes.CDLL(core_path)

        ptr, num = ctypes.c_void_p, ctypes.c_int
        signatures = {
            "create": (ptr, [ptr, ptr, ptr]),
            "ctor": (ptr, [ptr, ptr, ptr]),
            "set_widget": (None, [ptr, ptr, num]),
            "dock_manager": (ptr, [ptr]),
            "dock_area": (ptr, [ptr]),
            "add": (ptr, [ptr, num, ptr, ptr, num]),
            "add_tab_to_area": (ptr, [ptr, ptr, ptr, num]),
            "add_floating": (ptr, [ptr, ptr]),
        }
        self.fn = {}
        for key, symbol in _ADS_SYMBOLS.items():
            if symbol not in ads_exports:
                continue
            function = ads_dll[symbol]
            function.restype, function.argtypes = signatures[key]
            self.fn[key] = function
        missing = [k for k in ("set_widget", "dock_manager", "dock_area", "add",
                               "add_tab_to_area", "add_floating") if k not in self.fn]
        if missing or ("create" not in self.fn and "ctor" not in self.fn):
            raise RuntimeError("fonctions ADS manquantes : {}".format(missing))

        self.qstring_fn = None
        for symbol, encoding in _QSTRING_SYMBOLS:
            if symbol in core_exports:
                function = core_dll[symbol]
                # Fonction statique qui renvoie un QString : MSVC x64 passe
                # l'adresse du resultat en premier argument cache.
                function.restype = ptr
                function.argtypes = [ptr, ptr, num]
                self.qstring_fn, self.qstring_encoding = function, encoding
                break
        if self.qstring_fn is None:
            raise RuntimeError("QString::fromUtf16 introuvable dans QtCore")

    def qstring(self, text):
        ctypes = self.ctypes
        result = ctypes.create_string_buffer(16)  # un QString Qt5 = 1 pointeur
        if self.qstring_encoding == "utf16":
            data = ctypes.create_unicode_buffer(text)
            size = len(data) - 1
        else:
            encoded = text.encode("utf-8" if self.qstring_encoding == "utf8" else "latin-1", "replace")
            data = ctypes.create_string_buffer(encoded)
            size = len(encoded)
        self.qstring_fn(ctypes.addressof(result), ctypes.addressof(data), size)
        self.keep.append((result, data))
        return ctypes.addressof(result)

    def create_dock(self, manager, title):
        title_ptr = self.qstring(title)
        if "create" in self.fn:
            return self.fn["create"](manager, title_ptr, None)
        # ADS sans createDockWidget : allocation + constructeur. Meme CRT (ucrt)
        # que la DLL, pour que son delete a la fermeture libere ce bloc.
        crt = self.ctypes.cdll.ucrtbase
        crt.calloc.restype = self.ctypes.c_void_p
        crt.calloc.argtypes = [self.ctypes.c_size_t, self.ctypes.c_size_t]
        memory = crt.calloc(1, ADS_DOCK_ALLOC_BYTES)
        if not memory:
            raise MemoryError("allocation du panneau ADS")
        return self.fn["ctor"](memory, title_ptr, None)


def _ads():
    api = _STATE.get("ads_api")
    if api is None:
        try:
            api = _AdsApi()
        except Exception as exc:
            _log("Panneaux ADS indisponibles ({}) : dock Qt classique.".format(exc))
            api = False
        _STATE["ads_api"] = api
    return api or None


def _cpp(widget):
    return int(shiboken.getCppPointer(widget)[0])


class _SlotCaller(QObject):
    """Appelle un slot C++ d'un objet sans binding Python (ex. ads::CDockWidget).

    PySide2 n'a pas Q_ARG : on branche un signal sur le slot par son nom,
    on l'emet (appel direct, meme thread), puis on le debranche.
    """

    call_bool = Signal(bool)


def _invoke(widget, slot, *args):
    try:
        if not args:
            QMetaObject.invokeMethod(widget, slot)
            return
        caller = _STATE.get("slot_caller")
        if caller is None:
            caller = _STATE["slot_caller"] = _SlotCaller()
        signal_sig = SIGNAL("call_bool(bool)")
        slot_sig = SLOT("{}(bool)".format(slot))
        if not QObject.connect(caller, signal_sig, widget, slot_sig):
            raise RuntimeError("slot {}(bool) introuvable".format(slot))
        try:
            caller.call_bool.emit(bool(args[0]))
        finally:
            QObject.disconnect(caller, signal_sig, widget, slot_sig)
    except Exception as exc:
        _log("{}.{} : {}".format(widget.objectName(), slot, exc))


def _ads_docks():
    """Tous les panneaux ADS par objectName (flottants compris)."""
    docks = {}
    qapp = QApplication.instance()
    for widget in qapp.allWidgets() if qapp is not None else []:
        try:
            if widget.metaObject().className() == "ads::CDockWidget":
                docks[widget.objectName()] = widget
        except Exception:
            continue
    return docks


def _ads_layout_tabs():
    """objectName -> (infos de l'onglet, onglets de sa zone), via l'API Buildozer."""
    app_api = _resolve_attr("app")
    result = {}
    try:
        snapshot = app_api.get_ui_dock_layout_snapshot()
        for area in snapshot["dock_layout"]["dock_areas"]:
            for tab in area.get("tabs", []):
                result[tab.get("object_name", "")] = (tab, area.get("tabs", []))
    except Exception as exc:
        _log("Disposition des panneaux illisible : {}".format(exc))
    return result


def _ads_place(api, manager, dock, name, docks):
    """Premier placement : la ou il etait a la derniere fermeture, sinon en onglet
    avec Checkpoints Launcher, sinon en bas."""
    settings = _dock_settings()
    siblings = _settings_list(settings, name + "/ads_siblings")
    floating = str(settings.value(name + "/ads_floating", "false")).lower() == "true"
    auto_hide = str(settings.value(name + "/ads_autohide", "false")).lower() == "true"
    layout = _ads_layout_tabs()
    dock_ptr = _cpp(dock)

    def is_open(object_name):
        target = docks.get(object_name)
        if target is None:
            return False
        info = layout.get(object_name)
        return not info[0].get("is_closed", False) if info else target.isVisible()

    if floating and not siblings:
        api.fn["add_floating"](manager, dock_ptr)
        geometry = settings.value(name + "/ads_geometry", None)
        if geometry is not None:
            dock.window().restoreGeometry(geometry)
    else:
        for object_name in siblings + list(ADS_DEFAULT_TAB_WITH):
            if not is_open(object_name):
                continue
            area = api.fn["dock_area"](_cpp(docks[object_name]))
            if area:
                api.fn["add_tab_to_area"](manager, dock_ptr, area, -1)
                break
        else:
            api.fn["add"](manager, ADS_AREA_BOTTOM, dock_ptr, None, -1)
    if auto_hide:
        _invoke(dock, "setAutoHide", True)


def _ads_save_places():
    """Note la place des panneaux ADS des scripts (onglets voisins, flottant, epingle)."""
    if not _STATE["ads"]:
        return
    layout = _ads_layout_tabs()
    settings = _dock_settings()
    open_names = []
    for name, dock in list(_STATE["ads"].items()):
        if not _is_valid(dock):
            continue
        info = layout.get(dock.objectName())
        if info is None:
            if dock.isVisible():
                open_names.append(name)
            continue
        tab, area_tabs = info
        if not tab.get("is_closed", False) and _is_valid(_STATE["ads_content"].get(name)):
            open_names.append(name)
        siblings = [
            t.get("object_name", "") for t in area_tabs
            if t.get("object_name") != dock.objectName()
            and not t.get("object_name", "").startswith(DOCK_OBJECT_PREFIX)
        ]
        # Les voisins ouverts d'abord : c'est a cote d'eux qu'on se remettra.
        siblings.sort(key=lambda n: layout.get(n, ({}, []))[0].get("is_closed", False))
        floating = bool(tab.get("is_floating") or tab.get("is_in_floating_container"))
        settings.setValue(name + "/ads_siblings", siblings)
        settings.setValue(name + "/ads_floating", floating)
        settings.setValue(name + "/ads_autohide", bool(tab.get("is_auto_hide")))
        if floating:
            settings.setValue(name + "/ads_geometry", dock.window().saveGeometry())
    _STATE["ads_open"] = open_names
    _STATE["ads_saved"] = True


def _on_ads_content_destroyed(name):
    """L'outil s'est ferme (son bouton Close) : le panneau se ferme aussi.

    ADS garde un pointeur brut vers le contenu : on lui donne tout de suite un
    contenu de remplacement pour qu'il ne pointe pas sur un widget detruit.
    """
    _STATE["ads_content"].pop(name, None)
    if _STATE["cleaned"]:
        return
    dock = _STATE["ads"].get(name)
    api = _ads()
    if dock is None or not _is_valid(dock) or api is None:
        return
    placeholder = _STATE["ads_placeholder"].get(name)
    if placeholder is None or not _is_valid(placeholder):
        placeholder = QLabel("Ferme. Relance-le depuis le menu Scripts.")
        placeholder.setAlignment(Qt.AlignCenter)
        _STATE["ads_placeholder"][name] = placeholder
    api.fn["set_widget"](_cpp(dock), _cpp(placeholder), ADS_FORCE_SCROLL_AREA)
    _invoke(dock, "toggleView", False)
    _set_dock_open(name, False)


def _ads_show_existing(name):
    dock = _STATE["ads"].get(name)
    content = _STATE["ads_content"].get(name)
    if dock is None or not _is_valid(dock) or content is None or not _is_valid(content):
        return False
    _invoke(dock, "toggleView", True)
    _invoke(dock, "setAsCurrentTab")
    _invoke(dock, "raise")
    _set_dock_open(name, True)
    return True


def _ads_dock_widget(name, widget):
    """Met la fenetre du script dans un vrai panneau Buildozer (ADS)."""
    api = _ads()
    if api is None or shiboken is None:
        return None
    object_name = DOCK_OBJECT_PREFIX + name
    title = widget.windowTitle() or name
    docks = _ads_docks()
    dock = docks.get(object_name)  # panneau deja cree (outil ferme puis relance)
    created = dock is None
    if created:
        anchor = next((docks[n] for n in ADS_DEFAULT_TAB_WITH if n in docks), None)
        if anchor is None and docks:
            anchor = next(iter(docks.values()))
        if anchor is None:
            return None
        manager = api.fn["dock_manager"](_cpp(anchor))
        if not manager:
            return None
        dock_ptr = api.create_dock(manager, title)
        if not dock_ptr:
            return None
        dock = shiboken.wrapInstance(int(dock_ptr), QFrame)  # pas possede par Python
        # objectName avant l'ajout : ADS range ses panneaux par ce nom, et
        # Buildozer le note dans sa disposition sauvegardee.
        dock.setObjectName(object_name)

    widget.setWindowFlags(Qt.Widget)
    api.fn["set_widget"](_cpp(dock), _cpp(widget), ADS_FORCE_SCROLL_AREA)
    dock.setWindowTitle(title)
    if _STATE["escape_filter"] is None:
        _STATE["escape_filter"] = _EscapeFilter()
    widget.installEventFilter(_STATE["escape_filter"])
    widget.destroyed.connect(lambda *_args, n=name: _on_ads_content_destroyed(n))
    _STATE["ads"][name] = dock
    _STATE["ads_content"][name] = widget

    if created:
        _ads_place(api, manager, dock, name, docks)
    widget.show()
    _invoke(dock, "toggleView", True)
    _invoke(dock, "setAsCurrentTab")
    _invoke(dock, "raise")
    _set_dock_open(name, True)
    main_window = _get_main_window()
    if main_window is not None:
        _install_close_filter(main_window)
    _log("{} ouvert dans un panneau Buildozer.".format(name))
    return dock


def _ads_cleanup():
    """Avant la destruction : rend a Python ses widgets (contenu, remplacants).

    Un widget cree en Python mais detruit par son parent C++ ferait planter
    Shiboken a la fermeture : on le detache du panneau. Le panneau ADS reste
    a Buildozer, qui le detruit normalement.
    """
    widgets = list(_STATE["ads_content"].values()) + list(_STATE["ads_placeholder"].values())
    for widget in widgets:
        try:
            if _is_valid(widget):
                widget.hide()
                widget.setParent(None)
        except Exception:
            pass


class _MainCloseFilter(QObject):
    """Fermeture de Buildozer : note la place des panneaux, retire nos onglets.

    Buildozer ne connait pas nos pages en onglet ; on evite qu'il les trouve dans
    ses panneaux. Si la fermeture est annulee, on les remet en onglet.
    """

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Close and _STATE["ads"] and not _STATE["cleaned"]:
            _ads_save_places()
        if event.type() == QEvent.Close and _STATE["tabbed"] and not _STATE["cleaned"]:
            _save_dock_places()
            hosts = {}
            for name in list(_STATE["tabbed"].keys()):
                host = _tab_host(name)
                if host is not None:
                    hosts[name] = host
                    _take_out_of_tab(name)
            # Sauvegarde finale (aboutToQuit) : ils comptent toujours comme en onglet.
            _STATE["closing_tabs"] = hosts
            QTimer.singleShot(0, lambda h=hosts: _retab_if_still_open(h))
        return False


def _retab_if_still_open(hosts):
    main_window = _get_main_window()
    if _STATE["cleaned"] or main_window is None or not main_window.isVisible():
        return
    _STATE["closing_tabs"] = {}  # fermeture annulee
    for name, host in hosts.items():
        if _is_valid(host):
            _move_to_tab(name, host)


def _install_close_filter(main_window):
    if _STATE.get("close_filter") is None:
        _STATE["close_filter"] = _MainCloseFilter()
        main_window.installEventFilter(_STATE["close_filter"])


def _wrap_for_dock(widget):
    """Contenu dans une zone defilante : le dock peut devenir petit sans le casser."""
    widget.setMinimumSize(0, 0)
    scroll = QScrollArea()
    scroll.setObjectName(SCROLL_OBJECT_NAME)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    scroll.setMinimumSize(*DOCK_MIN_SIZE)
    return scroll


def _dock_widget(name, widget):
    """Place la fenetre que renvoie run() dans un dock de Buildozer."""
    # D'abord un vrai panneau Buildozer (ADS) ; dock Qt classique si impossible.
    try:
        ads_dock = _ads_dock_widget(name, widget)
    except Exception:
        _log("Panneau ADS impossible, dock Qt classique :\n" + traceback.format_exc())
        ads_dock = None
    if ads_dock is not None:
        return ads_dock

    main_window = _get_main_window()
    if main_window is None or not hasattr(main_window, "addDockWidget"):
        return None
    title = widget.windowTitle() or name
    _enable_free_docking(main_window)
    _log_dock_system(main_window)
    _install_close_filter(main_window)

    dock = QDockWidget(title, main_window)
    dock.setObjectName(DOCK_OBJECT_PREFIX + name)  # retrouve par saveState / restoreDockWidget
    dock.setAllowedAreas(Qt.AllDockWidgetAreas)
    dock.setFeatures(
        QDockWidget.DockWidgetClosable
        | QDockWidget.DockWidgetMovable
        | QDockWidget.DockWidgetFloatable
    )
    # La fenetre devient un simple panneau. run() l'a deja show(), mais rien
    # n'est peint avant le retour a la boucle d'evenements : pas de clignotement.
    widget.setWindowFlags(Qt.Widget)
    page = _wrap_for_dock(widget)
    dock.setWidget(page)
    _STATE["pages"][name] = page

    if _STATE["escape_filter"] is None:
        _STATE["escape_filter"] = _EscapeFilter()
    widget.installEventFilter(_STATE["escape_filter"])
    if _STATE["dock_menu_filter"] is None:
        _STATE["dock_menu_filter"] = _DockMenuFilter()
    dock.installEventFilter(_STATE["dock_menu_filter"])
    widget.destroyed.connect(lambda *_args, n=name: _on_dock_widget_destroyed(n))

    main_window.addDockWidget(DOCK_DEFAULT_AREA, dock)
    _apply_saved_place(main_window, dock, name)
    widget.show()
    dock.show()
    dock.raise_()

    _STATE["docks"][name] = dock
    _set_dock_open(name, True)

    # Il etait en onglet dans un panneau de Buildozer : on l'y remet.
    settings = _dock_settings()
    if str(settings.value(name + "/mode", "dock")) == "tab":
        host = _find_saved_host(
            main_window, _settings_list(settings, name + "/tab_host")
        )
        if host is not None:
            _move_to_tab(name, host)
            _log("{} remis en onglet dans son panneau.".format(name))
            return dock
    _log("{} docke dans Buildozer.".format(name))
    return dock


def restore_docks():
    """Au demarrage : rouvre les scripts qui etaient dockes a la fermeture."""
    if _STATE["docks_restored"] or _STATE["cleaned"]:
        return
    _STATE["docks_restored"] = True
    try:
        names = _settings_list(_dock_settings(), "open")
    except Exception:
        names = []
    for name in names:
        script = name + ".py"
        if os.path.isfile(os.path.join(_scripts_dir(), script)):
            _log("Reouverture du dock {}".format(name))
            _run_script(script)


def _cleanup_docks(main_window):
    """Avant la destruction de MAIN_WINDOW : detache les docks crees en Python."""
    # Pages en onglet dans un panneau de Buildozer : on les retire de ses onglets.
    for name in list(_STATE["tabbed"].keys()):
        host = _tab_host(name)
        page = _STATE["pages"].get(name)
        try:
            if host is not None and page is not None:
                host.removeTab(host.indexOf(page))
            if page is not None and _is_valid(page):
                page.hide()
                page.setParent(None)
        except Exception:
            pass
    _STATE["tabbed"] = {}
    for name, dock in list(_STATE["docks"].items()):
        if not _is_valid(dock):
            continue
        try:
            if main_window is not None and _is_valid(main_window):
                main_window.removeDockWidget(dock)
            dock.hide()
            dock.setParent(None)
        except Exception:
            pass
    if main_window is not None and _is_valid(main_window):
        for child in list(main_window.findChildren(QDockWidget)):
            if _is_valid(child) and child.objectName().startswith(DOCK_OBJECT_PREFIX):
                try:
                    main_window.removeDockWidget(child)
                    child.hide()
                    child.setParent(None)
                except Exception:
                    pass


def _populate_menu(menu):
    menu.clear()
    script_names = _list_scripts()
    folder = _scripts_dir()

    if not script_names:
        empty_action = QAction("(aucun script dans {})".format(folder), menu)
        empty_action.setEnabled(False)
        menu.addAction(empty_action)
    else:
        for script_name in script_names:
            label = os.path.splitext(script_name)[0]
            action = QAction(label, menu)
            action.setToolTip(os.path.join(folder, script_name))
            action.triggered.connect(
                lambda checked=False, name=script_name: _run_script(name)
            )
            menu.addAction(action)

    # Placement des docks ouverts (meme menu que le clic droit sur leur titre),
    # rempli a l'ouverture car les docks s'ouvrent apres la creation du menu.
    menu.addSeparator()
    docks_menu = menu.addMenu("Placer les docks")
    docks_menu.aboutToShow.connect(lambda m=docks_menu: _fill_docks_menu(m))
    diag_action = QAction("Diagnostic des panneaux (console)", menu)
    diag_action.triggered.connect(_dump_panels)
    menu.addAction(diag_action)

    menu.addSeparator()
    refresh_action = QAction("Rafraichir la liste", menu)
    refresh_action.triggered.connect(install_scripts_menu)
    menu.addAction(refresh_action)

    open_dir_action = QAction("Ouvrir le dossier scripts", menu)
    open_dir_action.triggered.connect(
        lambda: os.startfile(folder) if os.path.isdir(folder) else None
    )
    menu.addAction(open_dir_action)
    return script_names


def cleanup_scripts_ui():
    """
    Detache les widgets crees en Python AVANT la destruction C++ de MAIN_WINDOW.
    Evite le double-free / use-after-free Shiboken au quit.
    """
    if _STATE["cleaned"]:
        return
    _STATE["cleaned"] = True
    _log("Cleanup UI Scripts avant fermeture...")

    main_window = None
    try:
        main_window = _get_main_window()
    except Exception:
        main_window = None

    # 0) Docks : noter lesquels sont ouverts (reouverts au demarrage), puis detacher
    try:
        if not _STATE["ads_saved"]:
            _ads_save_places()  # deja fait a la fermeture de la fenetre, sinon ici
        _save_dock_places()
        _ads_cleanup()
        _cleanup_docks(main_window)
    except Exception as exc:
        _log("Cleanup docks: {}".format(exc))

    # 1) Toolbar
    toolbar = _STATE.get("toolbar")
    try:
        if main_window is not None and _is_valid(main_window):
            # Detache toute toolbar Scripts eventuelle
            for child in list(main_window.findChildren(QToolBar)):
                if not _is_valid(child):
                    continue
                if child.objectName() == TOOLBAR_OBJECT_NAME or child is toolbar:
                    try:
                        main_window.removeToolBar(child)
                    except Exception:
                        pass
                    try:
                        child.hide()
                        child.setParent(None)
                    except Exception:
                        pass
        elif toolbar is not None and _is_valid(toolbar):
            try:
                toolbar.hide()
                toolbar.setParent(None)
            except Exception:
                pass
    except Exception as exc:
        _log("Cleanup toolbar: {}".format(exc))

    # 2) Menu bar entry
    try:
        if main_window is not None and _is_valid(main_window):
            menu_bar = main_window.menuBar()
            if menu_bar is not None and _is_valid(menu_bar):
                for action in list(menu_bar.actions()):
                    try:
                        menu = action.menu()
                    except Exception:
                        menu = None
                    if menu is None or not _is_valid(menu):
                        continue
                    if (
                        menu.objectName() == MENU_OBJECT_NAME
                        or menu.title() == MENU_TITLE
                        or menu is _STATE.get("menu")
                    ):
                        try:
                            menu_bar.removeAction(action)
                        except Exception:
                            pass
                        try:
                            menu.setParent(None)
                        except Exception:
                            pass
    except Exception as exc:
        _log("Cleanup menu: {}".format(exc))

    # 3) Drop Python refs (ne PAS deleteLater pendant le quit)
    for key in ("tool_menu", "tool_button", "toolbar", "menu"):
        _STATE[key] = None
    _STATE["docks"] = {}

    _log("Cleanup UI Scripts termine.")


def _ensure_cleanup_hook(main_window):
    if _STATE["cleanup_connected"]:
        return
    qapp = QApplication.instance()
    if qapp is not None:
        try:
            qapp.aboutToQuit.connect(cleanup_scripts_ui)
            _STATE["cleanup_connected"] = True
        except Exception as exc:
            _log("aboutToQuit connect failed: {}".format(exc))

    # Ceinture + bretelles: aussi sur destruction de la main window
    if main_window is not None and _is_valid(main_window):
        try:
            main_window.destroyed.connect(lambda *_: cleanup_scripts_ui())
        except Exception:
            pass


def _detach_existing_ui(main_window):
    """Retire une installation precedente sans deleteLater agressif."""
    if main_window is None or not _is_valid(main_window):
        return

    for child in list(main_window.findChildren(QToolBar)):
        if not _is_valid(child):
            continue
        if child.objectName() == TOOLBAR_OBJECT_NAME:
            try:
                main_window.removeToolBar(child)
                child.hide()
                child.setParent(None)
            except Exception:
                pass

    menu_bar = main_window.menuBar()
    if menu_bar is None or not _is_valid(menu_bar):
        return
    for action in list(menu_bar.actions()):
        try:
            menu = action.menu()
        except Exception:
            continue
        if menu is None or not _is_valid(menu):
            continue
        if menu.objectName() == MENU_OBJECT_NAME or menu.title() == MENU_TITLE:
            try:
                menu_bar.removeAction(action)
                menu.setParent(None)
            except Exception:
                pass


def _install_menubar(main_window):
    menu_bar = main_window.menuBar()
    if menu_bar is None:
        _log("menuBar() est None")
        return None, []

    scripts_menu = menu_bar.addMenu(MENU_TITLE)
    scripts_menu.setObjectName(MENU_OBJECT_NAME)
    script_names = _populate_menu(scripts_menu)
    _STATE["menu"] = scripts_menu
    return scripts_menu, script_names


def _install_toolbar(main_window):
    # Parent assigne uniquement via addToolBar (evite double parenthood).
    toolbar = QToolBar("Scripts")
    toolbar.setObjectName(TOOLBAR_OBJECT_NAME)
    toolbar.setMovable(True)
    try:
        toolbar.setIconSize(main_window.toolBarIconSize())
    except Exception:
        pass

    button = QToolButton(toolbar)
    button.setObjectName(TOOLBUTTON_OBJECT_NAME)
    button.setText(MENU_TITLE)
    button.setToolButtonStyle(Qt.ToolButtonTextOnly)
    button.setPopupMode(QToolButton.InstantPopup)
    button.setToolTip("Scripts Python: {}".format(_scripts_dir()))

    menu = QMenu(button)
    menu.setObjectName(MENU_OBJECT_NAME + "Toolbar")
    script_names = _populate_menu(menu)
    button.setMenu(menu)

    toolbar.addWidget(button)
    main_window.addToolBar(Qt.TopToolBarArea, toolbar)
    toolbar.show()

    _STATE["toolbar"] = toolbar
    _STATE["tool_button"] = button
    _STATE["tool_menu"] = menu
    return toolbar, script_names


def install_scripts_menu():
    if _STATE["cleaned"]:
        # App en cours de fermeture: ne rien recreer.
        return None

    _STATE["scripts_dir"] = _resolve_scripts_dir()
    main_window = _get_main_window()
    if main_window is None:
        _log("Fenetre principale introuvable — nouvel essai dans 500ms.")
        QTimer.singleShot(500, install_scripts_menu)
        return None

    _ensure_cleanup_hook(main_window)

    try:
        _detach_existing_ui(main_window)
        _, names_menu = _install_menubar(main_window)
        _, names_tb = _install_toolbar(main_window)
        names = names_menu or names_tb
        _log(
            "Menu + toolbar installes ({} script(s)) depuis {}".format(
                len(names), _scripts_dir()
            )
        )
        if not _STATE["docks_restored"]:
            QTimer.singleShot(DOCK_RESTORE_DELAY_MS, restore_docks)
        return True
    except Exception as exc:
        _log("Echec installation: {}".format(exc))
        print(traceback.format_exc())
        return None


_log("Chargement depuis {}".format(_resolve_scripts_dir()))
# Une seule installation differee (pas de double timer qui recree/detruit).
QTimer.singleShot(0, install_scripts_menu)
