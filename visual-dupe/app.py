import sys
import logging
from PySide6.QtWidgets import QApplication
from ui.main_window import MainWindow
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("visual_dupe.log")
    ]
)

logger = logging.getLogger(__name__)

def main():
    # Make sure we're in the right directory so relative paths (like cache.db) work
    if getattr(sys, 'frozen', False):
        application_path = os.path.dirname(sys.executable)
    else:
        application_path = os.path.dirname(os.path.abspath(__file__))
    os.chdir(application_path)
    
    app = QApplication(sys.argv)
    
    app.setStyle("Fusion") # Better cross-platform look
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
