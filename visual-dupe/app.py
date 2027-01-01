import logging
import os
import sys


def _resolve_application_path() -> str:
    from config.settings import get_data_dir
    return get_data_dir()


def _configure_logging(app_path: str):
    log_path = os.path.join(app_path, "visual_dupe.log")
    handlers = [logging.FileHandler(log_path, encoding="utf-8")]
    # In --windowed frozen builds sys.stdout may be None
    if sys.stdout is not None:
        handlers.insert(0, logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        handlers=handlers,
    )


def _install_excepthook():
    logger = logging.getLogger(__name__)

    def _handle_exception(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_traceback))

    sys.excepthook = _handle_exception


def main():
    application_path = _resolve_application_path()
    os.chdir(application_path)
    _configure_logging(application_path)
    _install_excepthook()

    # Import Qt / app modules AFTER chdir and logging setup so config.json/log paths resolve cleanly
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from config.settings import APP_VERSION, get_resource_path
    from ui.main_window import MainWindow

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VisualDupe.Desktop.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("Visual Dupe")
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")

    icon_path = get_resource_path(os.path.join("ui", "assets", "visual_dupe.ico"))
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
        app.setWindowIcon(app_icon)

    window = MainWindow()
    if os.path.exists(icon_path):
        window.setWindowIcon(QIcon(icon_path))
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
