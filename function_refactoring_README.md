# ARQ Function Refactoring

This project reorganizes ARQ worker functions from the original locations in `worker` and `worker/tasks` directories into a more structured approach in `worker/tasks_refactored`.

## Overview

The refactoring involved two main steps:

1. **Manual stub creation**: Initial creation of stub files with function signatures and comments indicating the original location.
2. **Automated code transfer**: A Python script to transfer the actual code from original files to the new refactored files.

## Refactoring Script

The `refactor_tasks.py` script handles the transfer of function implementations from original locations to the refactored files. 

### How it works

1. The script scans through all Python files in the `tasks_refactored` directory
2. For each file, it looks for placeholder functions with the format:
   ```python
   def function_name(*args, **kwargs):
       # Original function_name moved from source_file.py
       pass
   ```
3. It extracts the function name and source file from the comment
4. It finds the original function implementation in the source file
5. It copies the import statements from the original files to the refactored file
6. It replaces the placeholder with the original function code
7. It adds a reference comment with the line number from the original file
8. It removes the function from the original source file

### Key features

- Preserves the original function's async/sync status
- Maintains the original function body while adapting the signature
- Handles multi-line function signatures and decorators
- Adds line number references for easy future reference
- Supports various comment formats for specifying source files
- Copies import statements from original files, adjusting relative imports as needed
- Removes functions from original files after transferring them
- Handles duplicate imports and merges imports from multiple source files

## Running the Script

To run the refactoring script:

```bash
cd /path/to/project
python refactor_tasks.py
```

## Function Mappings

The script maintains a direct mapping of functions to their source files in `FUNCTION_TO_FILE_MAP` for known functions. This ensures that even if the comment format is unclear, the script can find the correct source file.

## Function Organization

The refactored functions are organized into logical groups:

- `brief_tasks.py`: Functions related to brief management
- `competitor_tasks.py`: Competitor analysis functions
- `insights_tasks.py`: AI insights generation
- `keyword_tasks.py`: Keyword extraction and analysis
- `orchestrator.py`: Process orchestration functions
- `page_analysis_tasks.py`: Page content analysis
- `performance_tasks.py`: Performance metrics functions
- `serp_tasks.py`: SERP API related functions
- `tracked_page_tasks.py`: Tracked page management functions

## Advantages of the New Structure

1. **Better organization**: Functions are grouped by their purpose
2. **Easier maintenance**: Related functionality is kept together
3. **Improved readability**: Smaller files with focused functionality
4. **Easier testing**: Isolated functions are easier to test
5. **Documentation**: Source references make it clear where the code originated
6. **Reduced duplication**: Original functions are removed to avoid duplicate code
7. **Proper imports**: Import statements are correctly transferred and adjusted

## Future Improvements

The refactored code structure sets the stage for:

1. Adding proper unit tests for each function group
2. Implementing more robust error handling
3. Improving documentation
4. Standardizing function signatures and return values
5. Potentially removing unused imports and optimizing the import structure 