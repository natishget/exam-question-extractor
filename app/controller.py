import sys
from PyQt6.QtCore import QObject, pyqtSignal, QRunnable, QThreadPool
from PyQt6.QtWidgets import QMessageBox

# Import core services
from app.core.gemini_client import GeminiClient
from app.core.file_processor import FileProcessor 
from app.core.pdf_generator import PDFGenerator 

# --- Essential Threading Classes ---
class WorkerSignals(QObject):
    finished = pyqtSignal(object) # object is the result (dict) or Exception

class ExtractionWorker(QRunnable):
    """Worker thread for the blocking Gemini API call."""
    def __init__(self, client, file_path, custom_prompt):
        super().__init__()
        self.client = client
        self.file_path = file_path
        self.custom_prompt = custom_prompt
        self.signals = WorkerSignals()

    def run(self):
        try:
            result = self.client.extract_questions_from_file(
                file_path=self.file_path,
                custom_prompt=self.custom_prompt
            )
            self.signals.finished.emit(result)
        except Exception as e:
            self.signals.finished.emit(e)
# ------------------------------------


class AppController(QObject):
    """Manages application logic, connecting the UI (View) to Core Services (Model)."""
    
    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.threadpool = QThreadPool()
        
        # Initialize Core Services
        try:
            # Assumes config.json is in the root directory for simplicity
            self.gemini_client = GeminiClient(config_path='config.json') 
            self.file_processor = FileProcessor()
            self.pdf_generator = PDFGenerator()
        except Exception as e:
            msg = f"Initialization Error. Check API key in config.json: {e}"
            # This handles initialization errors before the main window is fully ready
            if self.main_window:
                self.main_window.extraction_failed(msg)
            # Re-raise to ensure the main application is aware of the failure
            raise

    def start_extraction(self, file_path: str, custom_prompt: str, model_name: str):
        """Starts the extraction process in a worker thread."""
        try:
            self.gemini_client.model = model_name
            worker = ExtractionWorker(self.gemini_client, file_path, custom_prompt)
            worker.signals.finished.connect(self._extraction_finished)
            self.threadpool.start(worker)
            
        except Exception as e:
            error_message = f"Failed to start extraction thread: {e}"
            self.main_window.extraction_failed(error_message)

    def _extraction_finished(self, result_or_error):
        """Callback from the worker thread."""
        if isinstance(result_or_error, Exception):
            self.main_window.extraction_failed(str(result_or_error))
        else:
            self.main_window.extraction_complete(result_or_error)

    def save_to_excel(self, data: list, output_path: str):
        """Synchronously saves data to Excel/CSV."""
        try:
            self.main_window.update_status(f"Saving to {output_path}...")
            self.file_processor.export_to_excel(data, output_path)
            self.main_window.update_status(f"✅ Successfully saved Excel/CSV to {output_path}")
            QMessageBox.information(self.main_window, "Success", f"File saved successfully.")
        except Exception as e:
            self.main_window.extraction_failed(f"Error saving to Excel/CSV: {e}")
            
    def save_to_pdf(self, data: list, output_path: str):
        """Synchronously generates the PDF."""
        try:
            # NOTE: For a production app, this should also be in a worker thread
            self.main_window.update_status(f"Generating PDF to {output_path}... (May freeze UI briefly)")
            self.pdf_generator.generate_pdf(data, output_path)
            self.main_window.update_status(f"✅ Successfully generated PDF to {output_path}")
            QMessageBox.information(self.main_window, "Success", f"PDF generated successfully.")
        except Exception as e:
            self.main_window.extraction_failed(f"Error generating PDF. Check system LaTeX dependencies: {e}")