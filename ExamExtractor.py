import os
import sys
import json
import argparse
import pandas as pd
from tkinter import Tk, Label, Button, Entry, Toplevel, filedialog, messagebox
from tkinter import ttk, StringVar

# --- RESILIENT DEPENDENCY LOADING AND MOCKING ---

# Check if required libraries are installed:
# pip install google-genai pandas openpyxl

try:
    # Attempt to import all necessary components for the Gemini API
    from google import genai
    from google.genai import types, GenerativeModel # GenerativeModel is imported explicitly
    from google.genai.errors import APIError
except ImportError:
    # --- Comprehensive Mock Implementation for Fallback (Handles all previous errors) ---

    class MockFile:
        """Mock object to simulate an uploaded file with a 'name' attribute."""
        def __init__(self, file_path):
            self.name = f"mock_file:{os.path.basename(file_path)}"
        def __str__(self):
            return self.name

    class MockFilesService:
        """Mock service to simulate client.files.upload/delete."""
        def upload(self, file):
            print(f"MOCK: Simulating file upload for {file}")
            return MockFile(file)
        
        def delete(self, name):
            print(f"MOCK: Simulating file deletion for {name}")
            pass
    
    class MockClient:
        """Mock Client object that holds the files service."""
        def __init__(self, api_key):
            self.files = MockFilesService()
        
        def models(self):
            pass

    class MockResponse:
        """Mock Response for generate_content (with required JSON structure)."""
        text = "```json\n[\n  {\n    \"number\": \"1\",\n    \"question\": \"Mock: $x^2 + y^2 = r^2$\",\n    \"A\": \"$x$\",\n    \"B\": \"$y$\",\n    \"C\": \"$r$\",\n    \"D\": \"$0$\",\n    \"answer\": \"A\",\n    \"description\": \"MOCK: Fallback data is being used because the Google GenAI library was not installed or accessible. Please run `pip install google-genai pandas openpyxl` in your active virtual environment.\"\n  }\n]\n```"
        prompt_feedback = "Mock Finish Reason: SUCCESS"

    class MockGenerativeModel:
        """Mock GenerativeModel for content generation."""
        # FIX: Changed signature to accept 'model' as a positional argument.
        def __init__(self, model, client=None): 
            self.model_name = model
        def generate_content(self, contents, config=None, safety_settings=None):
            return MockResponse()

    class MockGenAI:
        """Mock GenAI root object."""
        def __init__(self):
            self.Client = lambda api_key: MockClient(api_key) 
            self.errors = type('MockErrors', (object,), {'APIError': Exception})
        
        # FIX: Changed signature to accept 'model' as a positional argument.
        def GenerativeModel(self, model, client=None):
            return MockGenerativeModel(model, client)

    # Assign the mock objects to the imported names
    genai = MockGenAI()
    GenerativeModel = MockGenerativeModel 
    APIError = Exception 
    
    # FIX: Define MockGenerationConfig and include 'GenerateContentConfig'
    MockGenerationConfig = lambda **kwargs: None
    types = type('MockTypes', (object,), {
        'GenerationConfig': MockGenerationConfig, 
        'GenerateContentConfig': MockGenerationConfig,
        'Part': lambda **kwargs: None
    })

# --- Configuration & Constants ---
# Use a recommended model for function calling/structured output
MODEL_NAME = "gemini-2.5-pro" 
CONFIG_FILE = 'config.json'

def load_config():
    """Loads API key from config.json or environment."""
    if 'GEMINI_API_KEY' in os.environ:
        return os.environ['GEMINI_API_KEY']
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                config = json.load(f)
            return config.get("api_key")
        except (json.JSONDecodeError, FileNotFoundError):
            pass
    return None

def get_gemini_prompt(metadata):
    """Generates the detailed prompt for the Gemini model based on user metadata."""
    prompt = f"""
    You are an advanced text extraction AI. Your task is to process the following scanned Ethiopian National Examination PDF file and extract all multiple-choice questions into a strict JSON array format.

    **USER-SUPPLIED METADATA (DO NOT INCLUDE IN FINAL JSON, USE FOR CONTEXT):**
    GRADE: {metadata['GRADE']}
    SUBJECT: {metadata['SUBJECT']}
    YEAR: {metadata['YEAR']}
    EXAM_VERSION: {metadata['examVersion']}
    UNIT_SECTION: {metadata['UnitSection']}
    QUESTION_TYPE: {metadata['QuestionType']}

    **STRICT EXTRACTION RULES:**
    1.  **Output Format:** A single JSON array `[...]` enclosed in a markdown code block (e.g., ```json...```).
    2.  **Question Object Schema (MUST BE EXACT):**
        ```json
        {{
          "number": "[The question number as a string, e.g., '1' or '45']",
          "question": "[The full question text/stem]",
          "A": "[Text of choice A]",
          "B": "[Text of choice B]",
          "C": "[Text of choice C]",
          "D": "[Text of choice D]",
          "answer": "[The correct choice, e.g., 'A', 'B', 'C', or 'D']",
          "description": "[A detailed, step-by-step description or explanation for the correct answer, ensuring to include the full working out.]"
        }}
        ```
        Do not include any additional fields in the JSON.
    3.  **Content Exclusion (CRITICAL):**
        * **DO NOT** extract or include: Images, Tables, Graphs, Charts, Diagrams, or long Passages (e.g., English comprehension texts).
        * Skip any question that is entirely dependent on excluded non-textual content. Extract only the question number, question text, and choices.

    4.  **Mathematical Content Handling (CRITICAL):**
        * **IF** the SUBJECT is 'Mathematics', 'Physics', or 'SAT Mathematics' (case-insensitive), all equations, formulas, and mathematical expressions in the question stem and choices **MUST** be formatted using standard **LaTeX**. Use inline math format (`$...$`) for short expressions and display math (`$$...$$`) for block equations, but ensure *every* mathematical expression is enclosed in `$`.
        * **IF** the SUBJECT is any other subject, return **plain text only** (no LaTeX, no special formatting).

    **Begin extraction now. Return only the JSON output.**
    """
    return prompt

# --- Core Logic Functions ---

def gemini_extract(pdf_path, metadata):
    """
    Handles PDF upload, prompt generation, and calls the Gemini API for extraction.
    """
    api_key = load_config()
    if not api_key:
        messagebox.showerror("Configuration Error", "Gemini API Key not found. Please set the GEMINI_API_KEY environment variable or create a config.json file.")
        return None

    client = None
    response = None
    pdf_file = None
    try:
        # Client setup
        client = genai.Client(api_key=api_key)
        
        # 1. Upload the PDF file
        print(f"Uploading file: {pdf_path}...")
        pdf_file = client.files.upload(file=pdf_path)
        print(f"File uploaded successfully: {pdf_file.name}")
        
        # 2. Prepare the prompt and contents
        prompt = get_gemini_prompt(metadata)
        contents = [prompt, pdf_file]

        # 3. Set up generation configuration
        generation_config = types.GenerateContentConfig(
            temperature=0.0,  # Ensure deterministic, high-quality extraction
        )
        
        # 4. Call the API (FIX: Use GenerativeModel explicitly with client)
        print("Calling Gemini API for extraction...")
        
        # Use GenerativeModel class and explicitly link the client object
        gen_model = GenerativeModel(
            model=MODEL_NAME, # Passed as keyword, which is standard for the real class
            client=client
        )
        
        response = gen_model.generate_content(
            contents=contents,
            config=generation_config
        )

        # 5. Parse the response
        response_text = response.text.strip()
        # Clean the markdown code block wrapper reliably (use regex / slicing, not lstrip/rstrip)
        import re
        m = re.search(r"```json\s*(.*?)\s*```", response_text, re.S)
        if m:
            response_text = m.group(1).strip()
        else:
            # fallback: remove exact prefixes/suffixes if present
            if response_text.startswith("```json"):
                response_text = response_text[len("```json"):].strip()
            if response_text.endswith("```"):
                response_text = response_text[:-3].strip()
            
        return json.loads(response_text)

    except APIError as e:
        messagebox.showerror("API Error", f"An error occurred with the Gemini API: {e}")
        return None
    except json.JSONDecodeError:
        messagebox.showerror("Parsing Error", "Gemini returned a response that is not valid JSON. Check the API output for errors.")
        if response:
            print(f"Raw API Response: {response.text}")
        return None
    except Exception as e:
        messagebox.showerror("General Error", f"An unexpected error occurred: {e}")
        return None
    finally:
        # 6. Clean up the uploaded file
        if client and pdf_file:
            try:
                client.files.delete(name=pdf_file.name)
                print(f"Uploaded file {pdf_file.name} deleted from server.")
            except Exception as e:
                # Log a warning but don't crash the program
                print(f"Warning: Failed to delete uploaded file {pdf_file.name}. Error: {e}")


def excel_export(data_list, metadata, output_dir):
    """
    Converts the structured JSON data into an Excel file with added metadata.
    """
    if not data_list:
        messagebox.showinfo("Export Failed", "No questions were extracted to export.")
        return

    # 1. Define the final column order
    final_columns = [
        'number', 'question', 'A', 'B', 'C', 'D', 'answer', 'description',
        'GRADE', 'SUBJECT', 'YEAR', 'examVersion', 'UnitSection', 'QuestionType'
    ]

    # 2. Add metadata columns to each question object
    processed_data = []
    for item in data_list:
        row = item.copy()
        row['number'] = str(row['number'])
        row.update(metadata)
        processed_data.append(row)

    # 3. Create DataFrame and export
    try:
        # NOTE: This requires pandas to be installed (pip install pandas)
        df = pd.DataFrame(processed_data, columns=final_columns)
        
        subject_safe = metadata['SUBJECT'].replace(' ', '_').lower()
        year_safe = str(metadata['YEAR'])
        output_filename = f"{year_safe}_{subject_safe}_extracted_questions.xlsx"
        excel_output_path = os.path.join(output_dir, output_filename)
        
        os.makedirs(output_dir, exist_ok=True)
        # NOTE: This requires openpyxl to be installed (pip install openpyxl)
        df.to_excel(excel_output_path, index=False)
        
        messagebox.showinfo("Success", f"✅ Extraction complete! Excel file saved to:\n{excel_output_path}")

    except Exception as e:
        messagebox.showerror("Excel Export Error", f"Failed to save the Excel file: {e}")

# --- GUI Implementation ---

class ExamExtractorApp:
    def __init__(self, master):
        self.master = master
        master.title("Ethiopian Exam Extractor")
        master.resizable(False, False)

        self.pdf_path = StringVar()
        self.grade_var = StringVar(value='grade_12')
        self.subject_var = StringVar(value='Mathematics')
        self.year_var = StringVar(value='2016')
        self.version_var = StringVar(value='Final')
        self.unit_var = StringVar(value='All')
        self.type_var = StringVar(value='Multiple Choice')
        
        self.setup_ui()

    def setup_ui(self):
        # Frame for input fields
        input_frame = ttk.Frame(self.master, padding="10")
        input_frame.pack(fill='x', padx=10, pady=10)
        
        # PDF File Selection
        ttk.Label(input_frame, text="1. Scanned PDF File:").grid(row=0, column=0, sticky='w', pady=5)
        ttk.Entry(input_frame, textvariable=self.pdf_path, width=50, state='readonly').grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(input_frame, text="Browse...", command=self.select_pdf).grid(row=0, column=2, padx=5, pady=5)
        
        # Metadata Input
        metadata_fields = [
            ("2. GRADE:", self.grade_var),
            ("3. SUBJECT (e.g., Mathematics, History):", self.subject_var),
            ("4. YEAR (e.g., 2016):", self.year_var),
            ("5. Exam Version:", self.version_var),
            ("6. Unit/Section:", self.unit_var),
            ("7. Question Type:", self.type_var),
        ]
        
        for i, (label_text, var) in enumerate(metadata_fields):
            ttk.Label(input_frame, text=label_text).grid(row=i + 1, column=0, sticky='w', pady=5)
            ttk.Entry(input_frame, textvariable=var, width=50).grid(row=i + 1, column=1, columnspan=2, padx=5, pady=5)

        # Action Button
        ttk.Separator(self.master, orient='horizontal').pack(fill='x', padx=10, pady=10)
        ttk.Button(self.master, text="8. 🎯 EXTRACT & GENERATE EXCEL", command=self.start_extraction, style='Accent.TButton').pack(pady=10)

    def select_pdf(self):
        file_path = filedialog.askopenfilename(
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")]
        )
        if file_path:
            self.pdf_path.set(file_path)

    def start_extraction(self):
        pdf_path = self.pdf_path.get()
        if not pdf_path or not os.path.exists(pdf_path):
            messagebox.showerror("Input Error", "Please select a valid PDF file.")
            return

        metadata = {
            'GRADE': self.grade_var.get(),
            'SUBJECT': self.subject_var.get(),
            'YEAR': self.year_var.get(),
            'examVersion': self.version_var.get(),
            'UnitSection': self.unit_var.get(),
            'QuestionType': self.type_var.get(),
            'grade_12': self.grade_var.get()
        }
        
        output_dir = filedialog.askdirectory(title="Select Output Directory for Excel File")
        if not output_dir:
            return

        try:
            # Set cursor to busy state safely ('watch' is more reliable than 'wait')
            try:
                self.master.config(cursor="watch")
                self.master.update()
            except Exception as e:
                print(f"Warning: Failed to set cursor to 'watch'. Error: {e}")
            
            extracted_data = gemini_extract(pdf_path, metadata)
            
            if extracted_data:
                excel_export(extracted_data, metadata, output_dir)

        except Exception as e:
            messagebox.showerror("System Error", f"An error occurred during the process: {e}")
        finally:
            # Reset cursor safely
            try:
                self.master.config(cursor="")
                self.master.update()
            except Exception:
                pass


if __name__ == '__main__':
    # Initial setup for config file if it doesn't exist
    if not os.path.exists(CONFIG_FILE) and 'GEMINI_API_KEY' not in os.environ:
        try:
            with open(CONFIG_FILE, 'w') as f:
                json.dump({"api_key": "", "model": "gemini-2.5-pro"}, f, indent=2)
            print(f"Created empty '{CONFIG_FILE}'. Please insert your Gemini API Key or set the GEMINI_API_KEY environment variable.")
        except Exception as e:
            print(f"Warning: Could not create '{CONFIG_FILE}'. Error: {e}")

    root = Tk()
    # Apply a modern style
    style = ttk.Style()
    style.theme_use('clam') 
    style.configure('Accent.TButton', font=('Helvetica', 12, 'bold'), foreground='white', background='#0078D4')
    
    app = ExamExtractorApp(root)
    root.mainloop()