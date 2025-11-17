import pandas as pd
import os
import json

def export_to_excel(json_data: list, metadata: dict, output_path: str):
    """
    Converts extracted JSON data and user metadata into a structured Excel file.
    
    Args:
        json_data (list): List of dictionaries (questions) from the Gemini output.
        metadata (dict): User-supplied exam metadata.
        output_path (str): The full path to save the .xlsx file.
    
    Returns:
        bool: True on success, False on failure.
    """
    if not json_data:
        print("Excel Export Error: No question data provided.")
        return False
    
    # 1. Create DataFrame from question data
    try:
        df = pd.DataFrame(json_data)
    except Exception as e:
        print(f"Excel Export Error: Failed to create DataFrame: {e}")
        return False

    # 2. Add metadata columns (as requested by user)
    # The user-provided metadata needs to be applied to every row.
    for key, value in metadata.items():
        # Ensure the column names exactly match the user's requirements
        df[key] = value

    # 3. Define the final column order
    FINAL_COLUMNS = [
        "number", "question", "A", "B", "C", "D", "answer", "description", 
        "GRADE", "SUBJECT", "YEAR", "examVersion", "UnitSection", 
        "QuestionType", "grade_12"
    ]
    
    # Reindex the DataFrame to match the required order
    # Fill any missing required columns with an empty string for consistency
    df = df.reindex(columns=FINAL_COLUMNS, fill_value="")

    # 4. Save to Excel
    try:
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            
        df.to_excel(output_path, index=False)
        return True
    except Exception as e:
        print(f"Excel Export Error: Failed to save file to {output_path}. Error: {e}")
        return False
