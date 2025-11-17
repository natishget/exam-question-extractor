# main_app.py
import sys
import os
import json
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QLineEdit, QPushButton,
    QComboBox, QMessageBox, QFileDialog, QStatusBar
)
from PyQt6.QtCore import QThread, pyqtSignal

# Import core modules
import core.gemini_extractor as gemini_module
from core.excel_exporter import export_to_excel

CONFIG_FILE = 'config.json'

def load_config():
    """Loads API key and model from config.json."""
    if not os.path.exists(CONFIG_FILE):
        return None, None
    try:
        with open(CONFIG_FILE, 'r') as f:
            config = json.load(f)
        return config.get("api_key"), config.get("model")
    except (json.JSONDecodeError, FileNotFoundError):
        return None, None

class ExamExtractorApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ethiopian Exam Extractor (Unified GUI)")
        self.setGeometry(100, 100, 900, 500)

        self.pdf_path = ""
        self.extracted_data = None
        self.api_key, self.model_name = load_config()
        # Detect whether the Gemini client package is available
        self.genai_available = getattr(gemini_module, 'genai', None) is not None

        self.init_ui()
        self.check_config()

    def check_config(self):
        """Verifies API key and model and updates status bar."""
        if not self.api_key:
            self.statusBar().showMessage("❌ ERROR: API Key is missing in config.json. Cannot run extraction.", 30000)
            self.run_button.setEnabled(False)
        elif not self.genai_available:
            self.statusBar().showMessage("❌ ERROR: Gemini client not installed. Install the Google Generative AI client to enable extraction.", 30000)
            self.run_button.setEnabled(False)
        else:
            # Ready, but we still require a PDF to be selected to enable the run button
            self.statusBar().showMessage(f"✅ Ready. Model: {self.model_name}", 5000)
            self.run_button.setEnabled(False)

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # --- File Selection Section ---
        file_selection_group = QWidget()
        file_layout = QGridLayout(file_selection_group)
        
        # 1. Input PDF Selector
        self.pdf_label = QLabel("Input PDF File:")
        self.pdf_path_input = QLineEdit("No PDF selected")
        self.pdf_path_input.setReadOnly(True)
        self.select_pdf_button = QPushButton("Select Exam PDF")
        self.select_pdf_button.clicked.connect(self.select_pdf_file)
        
        file_layout.addWidget(self.pdf_label, 0, 0)
        file_layout.addWidget(self.pdf_path_input, 0, 1)
        file_layout.addWidget(self.select_pdf_button, 0, 2)
        
        main_layout.addWidget(file_selection_group)

        # --- Metadata Input Section ---
        metadata_group = QWidget()
        meta_layout = QGridLayout(metadata_group)
        
        self.metadata_inputs = {}
        metadata_fields = [
            ("GRADE", ["10", "12", "EUEE"]), 
            ("SUBJECT", ["Mathematics", "Physics", "Chemistry", "Biology", "English", "SAT Mathematics", "General"]),
            ("YEAR", ["2016 E.C", "2017 E.C", "2018 E.C"]),
            ("examVersion", ["Final", "Mock", "Entrance"]),
            ("UnitSection", ["All", "Unit 1", "Unit 2"]),
            ("QuestionType", ["Multiple Choice", "True/False"]),
            ("grade_12", ["Yes", "No"])
        ]
        
        for i, (key, options) in enumerate(metadata_fields):
            row, col = divmod(i, 3)
            
            label = QLabel(f"{key}:")
            input_widget = QComboBox() if options else QLineEdit()
            
            if options:
                input_widget.addItems(options)
                # Set default subject for demo/testing
                if key == "SUBJECT":
                    input_widget.setCurrentText("Mathematics")
            else:
                input_widget.setText(f"Enter {key}")
            
            meta_layout.addWidget(label, row, col * 2)
            meta_layout.addWidget(input_widget, row, col * 2 + 1)
            self.metadata_inputs[key] = input_widget
        
        main_layout.addWidget(metadata_group)
        main_layout.addStretch()

        # --- Control Button Section ---
        controls_group = QWidget()
        controls_layout = QHBoxLayout(controls_group)
        
        self.run_button = QPushButton("🚀 1. Extract & Generate Excel")
        self.run_button.clicked.connect(self.start_workflow)
        self.run_button.setEnabled(False)
        
        controls_layout.addWidget(self.run_button)
        main_layout.addWidget(controls_group)

        # Status bar
        self.setStatusBar(QStatusBar(self))

    def select_pdf_file(self):
        """Opens a file dialog to select the input PDF."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Input PDF File", "", "PDF Files (*.pdf)"
        )
        if file_path:
            self.pdf_path = file_path
            self.pdf_path_input.setText(os.path.basename(file_path))
            # Enable run button if config is okay and PDF is selected
            if self.api_key and self.genai_available:
                self.run_button.setEnabled(True)
            self.statusBar().showMessage(f"PDF selected: {os.path.basename(file_path)}")
        else:
            self.pdf_path_input.setText("No PDF selected")
            self.run_button.setEnabled(False)

    def get_metadata(self) -> dict:
        """Collects all metadata from the GUI inputs."""
        metadata = {}
        for key, widget in self.metadata_inputs.items():
            if isinstance(widget, QComboBox):
                metadata[key] = widget.currentText()
            else:
                metadata[key] = widget.text()
        return metadata

    def start_workflow(self):
        """Initializes the extraction thread."""
        if not self.pdf_path or not os.path.exists(self.pdf_path):
            QMessageBox.warning(self, "Warning", "Please select a valid PDF file first.")
            return

        self.run_button.setEnabled(False)
        self.statusBar().showMessage("⏳ Step 1/2: Running Gemini Extraction... (API call in progress)", 0)
        
        metadata = self.get_metadata()
        
        # Prevent starting extraction if the Gemini client is not installed
        if not getattr(gemini_module, 'genai', None):
            QMessageBox.critical(self, "Error", "Gemini client is not installed. Install the Google Generative AI client package to enable extraction.")
            self.run_button.setEnabled(True)
            return

        self.thread = gemini_module.ExtractionThread(self.pdf_path, metadata, self.api_key, self.model_name)
        self.thread.extraction_finished.connect(self.on_extraction_finished)
        self.thread.start()

    def on_extraction_finished(self, questions_list):
        """Handles the result from the extraction thread and proceeds to Excel export."""
        self.run_button.setEnabled(True)
        
        if not questions_list:
            self.statusBar().showMessage("❌ Extraction FAILED. Check console for error details.", 30000)
            QMessageBox.critical(self, "Error", "Extraction failed. See console for details on API error or parsing.")
            return

        self.extracted_data = questions_list
        self.statusBar().showMessage(f"✅ Step 1/2: Extraction Complete! Extracted {len(questions_list)} questions.", 5000)

        # --- Step 2: Excel Generation ---
        self.statusBar().showMessage("⏳ Step 2/2: Generating Excel File...", 0)
        
        metadata = self.get_metadata()
        
        default_name = os.path.basename(self.pdf_path).replace('.pdf', f'_{metadata["SUBJECT"]}_extracted.xlsx')
        
        # Ask user where to save the Excel file
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Final Excel Output", default_name, "Excel Files (*.xlsx)"
        )

        if not file_path:
            self.statusBar().showMessage("Operation cancelled.", 5000)
            return

        success = export_to_excel(self.extracted_data, metadata, file_path)
        
        if success:
            self.statusBar().showMessage(f"🎉 Success! Excel saved to: {file_path}", 10000)
            QMessageBox.information(self, "Success", f"All questions have been extracted and saved to:\n{file_path}")
        else:
            self.statusBar().showMessage("❌ Excel Export FAILED. Check console for error details.", 30000)
            QMessageBox.critical(self, "Error", "Excel export failed. Check console output.")


if __name__ == '__main__':
    # Add the current directory to the path so modules can be imported correctly
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    
    app = QApplication(sys.argv)
    ex = ExamExtractorApp()
    ex.show()
    sys.exit(app.exec())