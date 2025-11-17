import sys
from PyQt6.QtWidgets import QApplication, QMessageBox
from app.ui.main_window import MainWindow
from app.controller import AppController

def main():
    app = QApplication(sys.argv)
    
    # Initialize components
    try:
        # Initialize the Controller first to check configuration (API Key)
        # Pass None for the main_window initially
        controller = AppController(None) 
        
        # Create the View
        main_window = MainWindow(controller)
        
        # Now set the main_window in the controller instance
        controller.main_window = main_window 
        
        main_window.show()
        sys.exit(app.exec())
        
    except Exception as e:
        # Handle fatal configuration errors (e.g., missing API key or bad config)
        QMessageBox.critical(None, "Fatal Error", f"Application failed to start: {e}\n\nPlease check your config.json or environment variables.")
        sys.exit(1)

if __name__ == '__main__':
    main()