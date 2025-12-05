#!/bin/bash

# --- CONFIGURATION ---
PYTHON_INTERPRETER="/home/aaron/CLASSify-2/backend/ml_classifier_trainer/venv_new/bin/python" # Or /path/to/your/venv/bin/python
PYTHON_SCRIPT="/home/aaron/CLASSify-2/backend/ml_classifier_trainer/agent_cronjob.py"
LOG_DIRECTORY="/home/aaron/CLASSify-2/backend/ml_classifier_trainer/logs/" # Make sure this directory exists and is writable!

# --- SCRIPT LOGIC ---

# Ensure the log directory exists
mkdir -p "$LOG_DIRECTORY"

# 1. Create a temporary log file with a unique name using the Process ID ($$).
temp_log_file="${LOG_DIRECTORY}temp_log_$$"

# 2. Run the Python script, redirecting all output (stdout and stderr) to the temp file.
# The user can now `tail -f` this temp_log_file while the script is running.
$PYTHON_INTERPRETER $PYTHON_SCRIPT > "$temp_log_file" 2>&1
exit_code=$? # Get the exit code of the Python script

# 3. Check the exit code and decide what to do with the log file.
if [ $exit_code -eq 1 ]; then
    # A job was processed. Rename the log file.
    
    # Read the LAST line of the temp log file to get the IDs.
    read report_id user_id < <(tail -n 1 "$temp_log_file")

    if [ "$user_id" = "0" ]; then
        # User ID is '0', so delete the log file and do nothing else.
        rm "$temp_log_file"
    else
        # User ID is NOT '0', proceed with the original renaming logic.
        if [ -n "$report_id" ] && [ -n "$user_id" ]; then
            # Both IDs were found and user_id is not '0'. Construct the final log filename.
            log_date=$(date +"%Y-%m-%d")
            final_log_file="${LOG_DIRECTORY}log_${log_date}_${report_id}_${user_id}.log"
            
            # Rename the temporary log file to its final name.
            mv "$temp_log_file" "$final_log_file"
        else
            # The script exited with 1, but we couldn't parse IDs. Rename to an error log.
            timestamp=$(date +"%Y-%m-%d_%H-%M-%S")
            error_log_file="${LOG_DIRECTORY}ERROR_parsing_ids_${timestamp}.log"
            mv "$temp_log_file" "$error_log_file"
        fi
    fi
elif [ $exit_code -eq 0 ]; then
    # No job was found in the queue. Delete the temporary log file.
    rm "$temp_log_file"
else
    # The script exited with an error code (e.g., 2).
    # Rename the temporary file to a permanent error log.
    timestamp=$(date +"%Y-%m-%d_%H-%M-%S")
    error_log_file="${LOG_DIRECTORY}ERROR_script_failed_${timestamp}.log"
    mv "$temp_log_file" "$error_log_file"
fi
