import requests
import re
import json

def decode_number(encoded):
    if len(encoded) != 16:
        raise ValueError("Encoded string must be 16 characters.")

    data = encoded[2:]

    idx1 = int(encoded[0], 16)
    idx2 = int(encoded[1], 16)

    # First digit from second header nibble
    first_digit = data[idx2]

    # Second digit from first header nibble
    second_digit = data[idx1]

    return int(first_digit + second_digit)

def get_cell_value(spreadsheet_id, cell, sheet_name="Sheet1"):
    """
    Read a single cell's value from a public Google Sheet.

    Parameters:
        spreadsheet_id (str): The ID from the sheet's URL.
                               e.g. in https://docs.google.com/spreadsheets/d/1AbCxyz.../edit
                               the ID is "1AbCxyz..."
        cell (str): Cell address in A1 notation, e.g. "A1", "B2", "AA10".
                     - Letter part = column (A, B, C ... Z, AA, AB ...)
                     - Number part = row (1-indexed)
                     - No spaces, case-insensitive (a1 and A1 both work)
        sheet_name (str): Name of the tab/sheet (default "Sheet1").
                           Must match the tab name exactly as shown in Google Sheets.

    Returns:
        The cell's value (str/number), or None if empty/not found.
    """
    try :
        cell = "A" + str(decode_number(cell))  # Convert binary to ASCII if needed
    except ValueError as e:
        print(f"Error decoding cell reference: {e}")
        return None

    print(f"Fetching cell {cell} from sheet '{sheet_name}' in spreadsheet ID '{spreadsheet_id}'...")
    url = (
        f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
        f"/gviz/tq?tqx=out:json&sheet={sheet_name}&range={cell}"
    )

    response = requests.get(url)
    response.raise_for_status()

    # Response looks like: google.visualization.Query.setResponse({...});
    # Strip the JS wrapper so we can parse it as JSON
    match = re.search(r"setResponse\((.*)\);", response.text, re.DOTALL)
    if not match:
        raise ValueError("Unexpected response format — check spreadsheet_id/sheet_name/sharing settings")

    data = json.loads(match.group(1))

    try:
        rows = data["table"]["rows"]
        if not rows or not rows[0]["c"] or rows[0]["c"][0] is None:
            return None
        return rows[0]["c"][0]["v"]
    except (KeyError, IndexError):
        return None


# Example usage:
if __name__ == "__main__":
    
    value = get_cell_value("1KF8ygdwJ_aVO7Tz5D6ME6cdZYrDhm952PJNe2ovoVCQ", "26lS1ATn0LMfsgAh", sheet_name="Sheet1")
    print("Cell value:", value)