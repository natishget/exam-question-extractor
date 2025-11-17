import os
import json
from google import genai
from google.generativeai import types
from google.generativeai.errors import APIError

class GeminiClient:
    """Handles all interaction with the Google Gemini API."""

    def __init__(self, config_path='config.json'):
        self.config_path = config_path
        self.api_key = None
        self.model = 'gemini-2.5-pro'
        self._load_config()
        self.client = self._initialize_client()

    def _load_config(self):
        """Loads API key and model from config.json or environment."""
        try:
            with open(self.config_path, 'r') as f:
                config = json.load(f)
            self.api_key = config.get("api_key")
            self.model = config.get("model", 'gemini-2.5-pro')
        except (FileNotFoundError, json.JSONDecodeError):
            self.api_key = os.environ.get("GEMINI_API_KEY")
        
        if not self.api_key:
            raise ValueError("API Key not found. Please set 'api_key' in config.json or use the GEMINI_API_KEY environment variable.")

    def _initialize_client(self):
        """Initializes the genai.Client."""
        try:
            return genai.Client(api_key=self.api_key)
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Gemini Client: {e}")

    def extract_questions_from_file(self, file_path: str, custom_prompt: str = "") -> dict:
        """Uploads a file, calls the Gemini model for extraction, and returns the structured data."""
        uploaded_file = None
        try:
            # 1. Upload the file (handles PDF, PNG, JPG)
            mime_type = self._get_mime_type(file_path)
            if mime_type is None:
                raise ValueError(f"Unsupported file type for extraction: {file_path}")
                
            uploaded_file = self.client.files.upload(file=file_path, mime_type=mime_type)

            # 2. Define the expected output structure
            extraction_schema = types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "question_number": types.Schema(type=types.Type.INTEGER),
                        "question_latex": types.Schema(type=types.Type.STRING, description="Full question with all math in $...$ or $$...$$. Use \\n for newlines."),
                        "options": types.Schema(
                            type=types.Type.OBJECT,
                            properties={"A": types.Schema(type=types.Type.STRING), "B": types.Schema(type=types.Type.STRING), "C": types.Schema(type=types.Type.STRING), "D": types.Schema(type=types.Type.STRING)},
                            required=["A", "B", "C", "D"]
                        ),
                        "correct_answer": types.Schema(type=types.Type.STRING, description="The letter (A, B, C, or D)."),
                        "explanation_latex": types.Schema(type=types.Type.STRING, description="Detailed explanation in LaTeX format."),
                    },
                    required=["question_number", "question_latex", "options", "correct_answer"]
                )
            )

            # 3. Construct the prompt
            system_instruction = (
                "You are an expert exam question extractor. Extract all multiple-choice questions "
                "from the document into the requested JSON schema. Ensure all mathematical expressions are "
                "correctly formatted as LaTeX. Do not include any text outside the JSON block."
            )
            prompt = f"{system_instruction}\n\nExtract the questions from the uploaded file. {custom_prompt}"

            # 4. Generate content
            response = self.client.models.generate_content(
                model=self.model,
                contents=[prompt, uploaded_file],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=extraction_schema,
                    safety_settings=[types.SafetySetting(category=cat, threshold=types.HarmBlockThreshold.BLOCK_NONE) for cat in types.HarmCategory]
                )
            )

            return json.loads(response.text)

        except APIError as e:
            raise Exception(f"Gemini API Error: {e}")
        except Exception as e:
            raise Exception(f"An unexpected error occurred during extraction: {e}")
        finally:
            if uploaded_file:
                # 5. Clean up
                self.client.files.delete(name=uploaded_file.name)

    def _get_mime_type(self, file_path):
        """Simple MIME type guesser."""
        ext = os.path.splitext(file_path)[-1].lower()
        if ext == '.pdf': return 'application/pdf'
        if ext in ['.jpg', '.jpeg']: return 'image/jpeg'
        if ext == '.png': return 'image/png'
        return None