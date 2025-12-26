import time
import random
import atexit
import threading
from collections import defaultdict
from typing import Dict, List

from gspread.exceptions import APIError
import gspread


# CONFIG
BATCH_SIZE = 10
MAX_RETRIES = 5
RETRY_BASE_SECONDS = 1.0

# State (per-process)
# batch_buffers: Dict[str, List[List]] = defaultdict(list)   # e.g. batch_buffers['result'] = [[...], ...]
# batch_headers: Dict[str, List[str]] = {}                   # e.g. batch_headers['result'] = ['col1','col2',...]
# buffer_locks: Dict[str, threading.Lock] = defaultdict(threading.Lock)

# Global buffers & locks
batch_buffers: Dict[str, List[List]] = defaultdict(list)
batch_headers: Dict[str, List[str]] = {}
buffer_locks: Dict[str, threading.Lock] = defaultdict(threading.Lock)


def _make_key(sheet_url: str, tab_name: str) -> str:
    return f"{sheet_url}::{tab_name}"


def _exponential_backoff_sleep(attempt: int):
    """Sleep for exponential backoff with jitter."""
    time.sleep(RETRY_BASE_SECONDS * (2 ** attempt) + random.random())


def _ensure_worksheet_and_header(sheet, tab_name: str, header: List[str]):
    """
    Ensure that a worksheet with `tab_name` exists and has `header` as row 1.
    Returns the worksheet object.
    Retries a few times to handle concurrent creation.
    """
    last_exc = None
    for attempt in range(3):
        try:
            try:
                worksheet = sheet.worksheet(tab_name)
            except Exception:
                # not exists -> create with a reasonable number of cols
                cols = max(len(header), 5)
                worksheet = sheet.add_worksheet(title=tab_name, rows="1000", cols=str(cols))

            # Check header (row 1); if missing or shorter than our header, update it.
            try:
                current_header = worksheet.row_values(1)
            except Exception:
                # some transient error reading header; try again
                current_header = []

            if not current_header or len(current_header) < len(header):
                # write header into A1 (gspread will expand columns)
                time.sleep(0.2+random.random())
                
                worksheet.update("A1", [header])
            return worksheet
        except Exception as e:
            last_exc = e
            # small sleep and retry to handle race conditions between processes creating the sheet
            time.sleep(1.5 + random.random())
    # if we got here, re-raise the last exception
    raise last_exc


def _append_rows_with_retries(worksheet, rows: List[List]):
    """Append rows to worksheet with exponential-backoff retries on transient errors."""
    if not rows:
        return
    for attempt in range(MAX_RETRIES):
        try:
            # append_rows appends a list of rows in a single API request
            # NOTE: signature: worksheet.append_rows(rows, value_input_option='RAW', insert_data_option='INSERT_ROWS')
            worksheet.append_rows(rows, value_input_option='RAW', insert_data_option='INSERT_ROWS')
            return
        except APIError as e:
            # common transient: quota / 429 or server 5xx
            # we retry for most APIError occurrences
            if attempt < MAX_RETRIES - 1:
                _exponential_backoff_sleep(attempt)
                continue
            else:
                raise
        except Exception:
            # network / unexpected error - also retry a few times
            if attempt < MAX_RETRIES - 1:
                _exponential_backoff_sleep(attempt)
                continue
            else:
                raise

def write_results_in_tab(
    sheet,                       
    suitable_results,            
    unsuitable_results,          
    mode: str,                   
    data=None,
    is_last_row: bool = False,
    batch_size: int = BATCH_SIZE 
):
    """
    Backwards-compatible: call like
      write_results_in_tab(sheet, suitable_results, unsuitable_results, "unsuitable", unsuitable_data)

    Internally:
      - determines tab_name ("result" for "suitable", else "unsuitable")
      - derives header from `data` (if dict) or infers it from existing items
      - stores row as a list of values
      - buffers and flushes in batches using composite key (sheet.url::tab_name)
    """

    # decide tab name (keeps your original mapping)
    tab_name = str(mode).lower()
    key = _make_key(sheet.url, tab_name)

    # --- derive header and row robustly ---
    header = None
    row = None

    if isinstance(data, dict):
        header = list(data.keys())
        row = list(data.values())
    elif isinstance(data, list):
        # data may be a row (list of values) or list-of-dicts (rare)
        if data and isinstance(data[0], dict):
            header = list(data[0].keys())
            row = list(data[0].values())
        else:
            row = data
            # try to infer header from previously seen structures
            if key in batch_headers:
                header = batch_headers[key]
            else:
                inferred = None
                # try infer from suitable_results / unsuitable_results if they contain dicts
                for candidate in (suitable_results, unsuitable_results):
                    if isinstance(candidate, list) and candidate:
                        first = candidate[0]
                        if isinstance(first, dict):
                            inferred = list(first.keys())
                            break
                        elif isinstance(first, list):
                            inferred = [f"col{i+1}" for i in range(len(first))]
                            break
                header = inferred or [f"col{i+1}" for i in range(len(row or []))]
    else:
        # fallback: try to treat data like a dict, else stringify
        try:
            header = list(data.keys())
            row = list(data.values())
        except Exception:
            header = batch_headers.get(key, [])
            row = [str(data)]

    # --- append to buffer (thread-safe) ---
    with buffer_locks[key]:
        # ensure header saved for this sheet/tab
        if key not in batch_headers and header is not None:
            batch_headers[key] = header

        # ensure buffer is always a list
        if not isinstance(batch_buffers.get(key), list):
            # print(f"[WARN] Buffer for {key} was {type(batch_buffers.get(key))}, resetting to []")
            batch_buffers[key] = []

        # append row (make sure it's a list)
        if not isinstance(row, list):
            row = [row]
        batch_buffers[key].append(row)

        # capture and clear if full (flush outside lock)
        rows_to_write = None
        if len(batch_buffers[key]) >= batch_size:
            rows_to_write = batch_buffers[key][:]
            batch_buffers[key].clear()

    # --- flush outside the lock if needed ---
    if rows_to_write:
        # ensure worksheet exists and header is present
        worksheet = _ensure_worksheet_and_header(sheet, tab_name, batch_headers.get(key, header or []))

        target_len = len(batch_headers.get(key, []))
        padded = []
        for r in rows_to_write:
            if len(r) < target_len:
                padded.append(r + [""] * (target_len - len(r)))
            else:
                padded.append(r)
        _append_rows_with_retries(worksheet, padded)



def flush_buffer(sheet: gspread.Spreadsheet, tab_name: str):
    key = _make_key(sheet.url, tab_name)

    with buffer_locks[key]:
        buffer = batch_buffers.get(key, [])
        if not isinstance(buffer, list):
            # print(f"[WARN] Buffer for {key} was {type(buffer)}, resetting to []")
            buffer = []
            batch_buffers[key] = []

        if not buffer:
            return  # nothing to flush

        # Get or create the worksheet
        try:
            worksheet = sheet.worksheet(tab_name)
        except gspread.exceptions.WorksheetNotFound:
            worksheet = sheet.add_worksheet(
                title=tab_name,
                rows=str(len(buffer) + 1),
                cols=str(len(buffer[0])),
            )
            # Write header row if we have one
            if key in batch_headers:
                worksheet.append_row(batch_headers[key])

        # Write buffered rows
        worksheet.append_rows(buffer)

        # Clear buffer
        batch_buffers[key] = []


# -------------------------
# Flush all buffers for a sheet
# -------------------------
def flush_all_buffers(sheet: gspread.Spreadsheet):
    """
    Flushes all tab buffers belonging to this sheet only.
    """
    for key in list(batch_buffers.keys()):
        if key.startswith(sheet.url + "::"):
            _, tab_name = key.split("::", 1)
            flush_buffer(sheet, tab_name)


def register_flush_on_exit(sheet):
    """
    Register an atexit handler that will flush buffers on process exit.
    Call this once (after having `sheet`).
    """
    atexit.register(lambda: flush_all_buffers(sheet))


def _update_cells_with_retries(worksheet, range_name: str, values: List[List]):
    """Update cells in worksheet with exponential-backoff retries on transient errors."""
    if not values or not range_name:
        return
    for attempt in range(MAX_RETRIES):
        try:
            # update updates a range of cells in a single API request
            worksheet.update(range_name, values, value_input_option='RAW')
            return
        except Exception as e:
            if "429" in str(e):
                wait_time = (2 ** attempt) + random.uniform(0, 1)
                print(f"⏳ Rate limit hit. Retrying in {wait_time:.2f}s...")
                time.sleep(wait_time)
            else:
                raise e

def mark_status_one_row(
    worksheet,
    process_type: str,
    position: str,
    status: str = "processed",
    all_records: list = None,
    headers: list = None
):
    """
    Update the status for a single row in the worksheet, using cached data.
    
    Args:
        worksheet: gspread worksheet object
        process_type: "search_by_name" or "search_by_domain"
        position: the value to search for (domain or company name)
        status: the new status value to set
        all_records: list of dicts from worksheet.get_all_records() (lowercased keys recommended)
        headers: optional list of headers from worksheet.row_values(1)

    Returns:
        True if updated, False if not found
    """
    try:
        
        

        row_header = "company name" if process_type == "search_by_name" else "domain"
        search_val = str(position).strip().lower()
        status_row = "status"

        # Check if all_records is empty before accessing first element
        if not all_records:
            return False, all_records

        for title in all_records[0]:
            if str(title).lower().strip() == row_header:
                row_header = title
            if str(title).lower().strip() == "status":
                status_row = title


        # Find matching row index
        row_index = None
        for idx, record in enumerate(all_records, start=2):  # row 1 is headers
            if str(record.get(status_row, "")).strip().lower() == "processed":
                continue
            record_val = str(record.get(row_header, "")).strip().lower()
            if process_type == "search_by_name" and record_val == search_val:
                row_index = idx
                break
            elif process_type == "search_by_domain" and search_val in record_val:
                row_index = idx
                break

        if row_index is None:
            print(f"⚠️ {row_header} '{position}' not found in sheet for status update")
            return False , all_records

        # Get or detect headers if not passed
        if not headers:
            headers = worksheet.row_values(1)

        # Find or create 'Status' column
        status_col_index = None
        for idx, header in enumerate(headers):
            
            if str(header).strip().lower() == "status":
                status_col_index = idx
                break

        if status_col_index is None:
            # Add 'Status' to the end of header row
            status_col_index = len(headers)
            headers.append("Status")
            worksheet.update("A1", [headers])
            status_row = "Status"  # update header row

        # Compute cell address
        status_col_letter = _column_index_to_letter(status_col_index)
        cell_address = f"{status_col_letter}{row_index}"

        # Update the cell with retry
        _update_cells_with_retries(worksheet, cell_address, [[status]])
        all_records[row_index-2][status_row] = status

        print(f"✅ Status updated for {row_header} '{position}' to '{status}'")
        return True, all_records
    except gspread.exceptions.APIError as e:
        time.sleep(1.5+random.random())
        print(f"❌ Error updating status for {row_header} '{position}' to '{status}': {e}")
        return mark_status_one_row(worksheet, process_type, position, status, all_records, headers)


# def mark_status_one_row(
#     sheet: gspread.Spreadsheet,
#     tab_name: str,
#     process_type: str,
#     position: str,
#     status: str
# ):
#     """
#     Update the status column for a specific domain in the Google Sheet.
    
#     Args:
#         sheet: gspread Spreadsheet object
#         tab_name: Name of the worksheet/tab (usually the first sheet)
#         domain: Domain value to search for in the 'domain' column
#         status: Status value to set (e.g., "processed", "unprocessed", "checked")
    
#     Returns:
#         True if update was successful, False if domain not found
#     """
#     try:
#         worksheet = sheet.worksheet(tab_name)
#     except gspread.exceptions.WorksheetNotFound:
#         # Try first worksheet if tab_name not found
#         worksheet = sheet.sheet1
        
#     # Get all records to find the row
#     all_records = worksheet.get_all_records()
#     row_index = None
#     row_header = None

#     if process_type == "search_by_name":
#         row_header = "company name"
#     elif process_type == "search_by_domain":
#         row_header = "domain"
    
#     all_data = [
#             {k.lower(): v for k, v in row.items()}  
#             for row in all_records
#         ]

    
#     for idx, record in enumerate(all_data, start=2):  # Start at 2 (row 1 is header)
#         # Check domain column (case-insensitive)
#         record_val = str(record.get(row_header, "")).strip().lower()
#         search_val = str(position).strip().lower()
#         if record_val == search_val:
#             row_index = idx
#             break

#     if row_index is None:
#         print(f"⚠️ {row_header} '{position}' not found in sheet for status update")
#         return False

#     # Get headers to find status column
#     headers = worksheet.row_values(1)
#     # Find or create status column
#     status_col_index = None
#     for idx, header in enumerate(headers):
#         if str(header).lower().strip() == "status":
#             status_col_index = idx
#             break
    
#     # If status column doesn't exist, add it
#     if status_col_index is None:
#         # Add status column at the end
#         status_col_index = len(headers)
#         # Update header row to add Status column
#         headers.append("Status")
#         worksheet.update("A1", [headers])
    
#     # Get column letter for status column
#     status_col_letter = _column_index_to_letter(status_col_index)
#     cell_address = f"{status_col_letter}{row_index}"
    
#     # Update the cell
#     _update_cells_with_retries(worksheet, cell_address, [[status]])
    
#     print(f"✅ Status updated for {row_header} '{position}' to {status}")
#     return True
def _column_index_to_letter(col_index: int) -> str:
    """Convert 0-based column index to A1 notation column letter (A, B, ..., Z, AA, AB, ...)."""
    result = ""
    col_index += 1  # Convert to 1-based
    while col_index > 0:
        col_index -= 1
        result = chr(65 + (col_index % 26)) + result
        col_index //= 26
    return result




