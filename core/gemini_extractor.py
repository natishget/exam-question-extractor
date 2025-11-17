import os
import json
import re
# Try possible GenAI client module names (different packages expose different namespaces)
genai = None
try:
    import google.generativeai as genai
except Exception:
    try:
        import google.genai as genai
    except Exception:
        try:
            import google_genai as genai
        except Exception:
            genai = None
from PyQt6.QtCore import QThread, pyqtSignal

# Define the exact JSON schema required by the user
JSON_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "number": {"type": "string", "description": "The question number."},
            "question": {"type": "string", "description": "The main question text, including any necessary LaTeX."},
            "A": {"type": "string", "description": "Option A text, including any necessary LaTeX."},
            "B": {"type": "string", "description": "Option B text, including any necessary LaTeX."},
            "C": {"type": "string", "description": "Option C text, including any necessary LaTeX."},
            "D": {"type": "string", "description": "Option D text, including any necessary LaTeX."},
            "answer": {"type": "string", "description": "The correct answer key (A, B, C, or D)."},
            "description": {"type": "string", "description": "The detailed explanation/description of the answer."}
        },
        "required": ["number", "question", "A", "B", "C", "D", "answer", "description"]
    }
}

LATEX_SUBJECTS = ["Mathematics", "Physics", "SAT Mathematics"]

def build_system_prompt(subject: str) -> str:
    """Constructs the Gemini system prompt based on the user's selected subject."""
    
    latex_instruction = ""
    if subject in LATEX_SUBJECTS:
        latex_instruction = (
            "**Crucial Rule: Since the subject is '{subject}', all equations, formulas, symbols, "
            "and mathematical expressions found in the question stem and options MUST be converted to "
            "LaTeX format, enclosed in '$...$' for inline math and '$$...$$' for display math."
        ).format(subject=subject)
    else:
        latex_instruction = (
            "**Crucial Rule: Since the subject is '{subject}', all content MUST be returned as clean "
            "plain text. DO NOT use LaTeX formatting or special characters (like $, _, ^, &, %)."
        ).format(subject=subject)

    prompt = f"""
    You are an advanced AI system for processing scanned Ethiopian National Examination documents. 
    Your task is to extract all multiple-choice question data from the provided PDF file and return it 
    in a clean, strict JSON array format.

    **Extraction Rules:**
    1. **Text-Only Extraction:** Only extract text-based multiple-choice questions.
    2. **Exclusions (Must Skip Completely):** Do not extract or include any Images, Tables, Graphs, Charts, Diagrams, or non-question Passages (e.g., English comprehension blocks). If a question depends on non-textual content, skip the non-textual part, but extract the text if it stands alone.
    3. **Content to Extract:** For each question, extract the question number, the question text, choices A, B, C, D, the correct answer, and a detailed description/explanation of the answer.
    4. **Mathematical Content Handling:** {latex_instruction}
    
    **Output Requirement:**
    Your entire response MUST be a JSON array containing the extracted questions. Do not include any text outside the JSON array.
    """
    return prompt.strip()

class ExtractionThread(QThread):
    """QThread to handle the long-running Gemini API call without freezing the GUI."""
    extraction_finished = pyqtSignal(object) # Emits the list of questions or None

    def __init__(self, pdf_path, metadata, api_key, model_name, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.metadata = metadata
        self.api_key = api_key
        self.model_name = model_name

    def run(self):
        questions_list = None
        pdf_file = None
        try:
            if genai is None:
                # Google Generative AI client not installed; emit an informative message
                print("Gemini Extraction Error: google.genai package is not installed.")
                questions_list = None
                return

            # Build prompt
            subject = self.metadata.get('SUBJECT', 'General')
            prompt = build_system_prompt(subject)

            # Support two styles of the SDK: older 'google.generativeai' and newer 'google.genai'
            if hasattr(genai, 'configure') and hasattr(genai, 'GenerativeModel'):
                # Old-style API (kept for compatibility)
                genai.configure(api_key=self.api_key)
                gen_model = genai.GenerativeModel(self.model_name)

                # Upload PDF if helper exists
                pdf_file = None
                try:
                    pdf_file = genai.upload_file(file=self.pdf_path)
                except Exception:
                    pdf_file = None

                generation_config = {
                    "response_mime_type": "application/json",
                    "response_schema": JSON_SCHEMA
                }

                # Run extraction
                if pdf_file:
                    response = gen_model.generate_content([prompt, pdf_file], generation_config=generation_config)
                else:
                    response = gen_model.generate_content([prompt], generation_config=generation_config)

                response_text = response.text.strip()

            elif hasattr(genai, 'Client'):
                # New google-genai Client API
                try:
                    client = genai.Client(api_key=self.api_key)
                except Exception as e:
                    print(f"Gemini Extraction Error: failed to create genai.Client: {e}")
                    questions_list = None
                    return

                # NOTE: For now we do not implement PDF upload with the new client wrapper.
                # We'll call models.generate_content with the prompt only and warn the user.
                print("Warning: PDF upload not implemented for google.genai client path; running prompt-only extraction.")

                try:
                    response = client.models.generate_content(model=self.model_name or 'gemini-2.1', contents=prompt)
                    response_text = getattr(response, 'text', str(response)).strip()
                except Exception as e:
                    print(f"Gemini Extraction Error: generation failed: {e}")
                    questions_list = None
                    return

            else:
                print("Gemini Extraction Error: Installed GenAI package is not compatible with this extractor.")
                questions_list = None
                return

            # Parse response: clean markdown code block reliably before JSON parsing
            m = re.search(r"```json\s*(.*?)\s*```", response_text, re.S)
            if m:
                json_string = m.group(1).strip()
            else:
                # fallback: remove exact prefixes/suffixes if present
                if response_text.startswith("```json"):
                    json_string = response_text[len("```json"):].strip()
                else:
                    json_string = response_text
                if json_string.endswith("```"):
                    json_string = json_string[:-3].strip()

            questions_list = json.loads(json_string)

        except Exception as e:
            print(f"Gemini Extraction Error: {e}")
            questions_list = None
        
        finally:
            # Clean up the uploaded file
            if pdf_file:
                try:
                    genai.delete_file(name=pdf_file.name)
                except:
                    pass
            
            self.extraction_finished.emit(questions_list)
