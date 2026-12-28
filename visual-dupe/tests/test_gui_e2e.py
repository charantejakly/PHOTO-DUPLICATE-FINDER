"""
Automated PySide6 GUI test suite for Visual Dupe.
Simulates real user workflow: adding folder, running scan, verifying results view, cards, stats, and navigation.
"""
import sys
import os
import shutil
import tempfile
import time

sys.path.insert(0, 'c:/PHOTO DUPLICATOR FINDER/visual-dupe')

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer, Qt
from ui.main_window import MainWindow
from ui.results_view import ResultsView
from ui.widgets.group_widget import GroupWidget
from ui.widgets.image_card import ImageCard
from tests.test_e2e_headless import create_test_dataset

def test_gui_workflow():
    print("=== STARTING PYSIDE6 GUI E2E TEST ===")
    
    # 1. Prepare test directory
    test_dir = os.path.join(tempfile.gettempdir(), 'visual_dupe_gui_test')
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)
    
    test_dir, created_files = create_test_dataset(test_dir)
    print(f"Created {len(created_files)} test files in {test_dir}")
    
    # 2. Instantiate QApplication and MainWindow
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.show()
    
    # 3. Simulate adding folder to HomeView
    home = win._home
    home.add_directories([test_dir])
    assert test_dir in home.directories, f"Failed to add folder {test_dir}"
    print("PASS: Folder added to HomeView successfully")
    
    # 4. Trigger scan
    print("Triggering scan via signal...")
    win._start_scan([test_dir])
    
    # Wait for ScanWorker background thread to finish
    worker = win._worker
    start_time = time.time()
    while worker.isRunning():
        app.processEvents()
        time.sleep(0.05)
        if time.time() - start_time > 30:
            raise RuntimeError("Scan timed out after 30s")
    
    # Process remaining GUI events so signals complete
    app.processEvents()
    time.sleep(0.2)
    app.processEvents()
    
    print(f"Scan finished in {time.time() - start_time:.2f}s")
    
    # 5. Verify navigation to ResultsView
    current_widget = win._stack.currentWidget()
    assert isinstance(current_widget, ResultsView), f"Expected ResultsView, got {type(current_widget)}"
    print("PASS: Main window automatically navigated to ResultsView upon scan completion")
    
    results = win._results_view
    assert results is not None, "ResultsView is None"
    
    # 6. Check results data
    print(f"Exact Duplicate Groups in UI: {len(results.exact_groups)}")
    print(f"Visual Similar Groups in UI: {len(results.visual_groups)}")
    assert len(results.exact_groups) > 0, "No exact duplicate groups in UI"
    assert len(results.visual_groups) > 0, "No visual similar groups in UI"
    
    # 7. Check rendered widgets in scroll area
    group_widgets = results.findChildren(GroupWidget)
    print(f"Found {len(group_widgets)} GroupWidget instances rendered in UI")
    assert len(group_widgets) >= 2, f"Expected at least 2 GroupWidgets, found {len(group_widgets)}"
    
    card_widgets = results.findChildren(ImageCard)
    print(f"Found {len(card_widgets)} ImageCard instances rendered in UI")
    assert len(card_widgets) > 0, "No ImageCard instances found"
    
    # 8. Test selection logic in UI
    first_card = card_widgets[0]
    print(f"Simulating selection on card: {first_card.filepath}")
    first_card.set_checked(True)
    app.processEvents()
    
    assert first_card.filepath in results.selected_files, "Card selection did not propagate to ResultsView"
    assert results.btn_delete.isEnabled(), "Delete button should be enabled when file is selected"
    print("PASS: Selection state updated correctly in footer bar")
    
    first_card.set_checked(False)
    app.processEvents()
    assert first_card.filepath not in results.selected_files, "Deselection failed"
    assert not results.btn_delete.isEnabled(), "Delete button should be disabled when nothing is selected"
    print("PASS: Deselection state updated correctly")
    
    # 9. Test "New Scan" button navigation back to HomeView
    results.go_home.emit()
    app.processEvents()
    assert win._stack.currentWidget() == win._home, "Failed to navigate back to HomeView"
    print("PASS: Navigation back to HomeView works correctly")
    
    # Cleanup
    win.close()
    if os.path.exists(test_dir):
        try:
            shutil.rmtree(test_dir)
        except Exception:
            pass
            
    print("\n" + "="*60)
    print("PYSIDE6 GUI E2E TEST PASSED CLEANLY")
    print("="*60)

if __name__ == '__main__':
    test_gui_workflow()
