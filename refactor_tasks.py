#!/usr/bin/env python3
"""
Script to transfer code from original worker task files to refactored files.
This script reads the original function implementation from source files and
updates the refactored files with the original code, adding a reference comment
with the line number.

It also:
1. Copies the import statements from original files to the refactored files
2. Removes the transferred functions from the original files
"""

import os
import re
import glob
from pathlib import Path
import ast
import io


def extract_function_from_source(source_file, function_name):
    """Extract a function from a source file using a line-by-line approach."""
    try:
        with open(source_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"  ⚠️ File not found: {source_file}")
        return None, None, None, None, None
    
    # Step 1: Find the function definition start line
    function_start_idx = None
    
    # First, look for a direct definition line
    for i, line in enumerate(lines):
        # Look for the function name followed by an opening parenthesis
        if re.search(rf'(async\s+)?def\s+{function_name}\s*\(', line):
            function_start_idx = i
            break
    
    # If not found, check for functions with decorators
    if function_start_idx is None:
        for i, line in enumerate(lines):
            if i < len(lines) - 1 and '@' in line:
                # Check the next few lines for the function definition
                for j in range(i+1, min(i+5, len(lines))):
                    if j < len(lines) and re.search(rf'(async\s+)?def\s+{function_name}\s*\(', lines[j]):
                        # Found a function with decorator(s)
                        # Find the first decorator
                        decorator_start = i
                        while decorator_start > 0 and '@' in lines[decorator_start-1]:
                            decorator_start -= 1
                        function_start_idx = decorator_start
                        break
                if function_start_idx is not None:
                    break
    
    if function_start_idx is None:
        print(f"  ⚠️ Function {function_name} not found in {source_file}")
        return None, None, None, None, None
    
    # Step 2: Extract the entire function by determining its scope
    function_lines = []
    
    # Add decorators if any
    i = function_start_idx
    while i < len(lines) and '@' in lines[i]:
        function_lines.append(lines[i])
        i += 1
    
    # At this point, i should be the index of the function definition line
    function_def_line_idx = i
    
    # Collect the function definition (might span multiple lines)
    function_def = []
    open_parens = 0
    
    # Collect the function definition line(s)
    while i < len(lines):
        line = lines[i]
        function_def.append(line)
        function_lines.append(line)
        
        # Count open parentheses for the function definition
        open_parens += line.count('(') - line.count(')')
        
        if open_parens == 0 and ':' in line:
            # Found the end of the function definition
            break
        
        i += 1
    
    if i >= len(lines) or open_parens != 0:
        print(f"  ⚠️ Invalid function definition for {function_name}")
        return None, None, None, None, None
    
    # Find the function body indentation level
    i += 1  # Move to the first line of the function body
    if i >= len(lines):
        print(f"  ⚠️ Function {function_name} has no body")
        return None, None, None, None, None
    
    # Skip any blank lines
    while i < len(lines) and not lines[i].strip():
        function_lines.append(lines[i])
        i += 1
    
    if i >= len(lines):
        print(f"  ⚠️ Function {function_name} has no body")
        return None, None, None, None, None
    
    # Get the indentation of the first non-empty line in the function body
    body_indent_match = re.match(r'^(\s+)', lines[i])
    if not body_indent_match:
        print(f"  ⚠️ Cannot determine indentation for function {function_name}")
        return None, None, None, None, None
    
    body_indent = body_indent_match.group(1)
    
    # Step 3: Collect all lines of the function body until we reach a line with the same or less indentation
    while i < len(lines):
        line = lines[i]
        
        # Empty lines or lines with just comments are part of the function
        if not line.strip() or line.strip().startswith('#'):
            function_lines.append(line)
            i += 1
            continue
        
        # Check if this line is outside the function (less indentation)
        line_indent_match = re.match(r'^(\s*)', line)
        line_indent = line_indent_match.group(1) if line_indent_match else ''
        
        if len(line_indent) < len(body_indent):
            # This line has less indentation than the function body, indicating the end of the function
            break
        
        # This line is part of the function
        function_lines.append(line)
        i += 1
    
    # Join all the lines to get the complete function
    function_text = ''.join(function_lines)
    
    return function_text, function_start_idx + 1, function_lines, function_start_idx, i  # +1 for 1-indexed line numbers


def extract_source_filename(comment_line):
    """Extract the source filename from a comment line."""
    # Try different comment patterns
    patterns = [
        r'Original\s+.*?moved from\s+([\w.]+)\.',  # Original xxx moved from yyy.
        r'Original\s+.*?logic moved from\s+([\w.]+)\.',  # Original xxx logic moved from yyy.
        r'Original\s+([\w.]+)',  # Original xxx (assuming it's the filename)
        r'from\s+([\w.]+)\.py',  # from xxx.py
        r'moved from\s+([\w.]+)',  # moved from xxx
    ]
    
    for pattern in patterns:
        match = re.search(pattern, comment_line)
        if match:
            return match.group(1)
    
    return None


# Direct mapping of functions to their source files
FUNCTION_TO_FILE_MAP = {
    # functions.py
    "attach_missing_sections": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/functions.py",
    "serp_api_search": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/functions.py",
    "extract_headings_from_snapshot": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/functions.py",
    "process_brief": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/functions.py",
    "tracked_page_scrape": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/functions.py",
    "competitor_page_scrape": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/functions.py",
    "analyze_competitor_content": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/functions.py",
    
    # ai_insights_tasks.py
    "process_all_ai_insights": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/ai_insights_tasks.py",
    
    # analyze_page_snapshot.py
    "analyze_page_snapshot": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/analyze_page_snapshot.py",
    
    # keyword_extraction.py
    "extract_keywords_from_snapshot": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "extract_keywords": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "calculate_competitor_usage_and_gap": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "get_related_keywords_semrush": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "get_google_autocomplete_suggestions": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "generate_keywords_from_seed": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "get_keyword_intents": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "get_keyword_embeddings": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "score_keywords": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    "get_keyword_data_from_semrush": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_extraction.py",
    
    # keyword_placement.py
    "analyze_and_create_keyword_placements": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/keyword_placement.py",
    
    # page_performance.py
    "fetch_page_performance": "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks/page_performance.py",
}


def get_source_file_path(source_file_name, function_name=None):
    """Determine the absolute path to the source file."""
    # First check if we have a direct mapping for this function
    if function_name and function_name in FUNCTION_TO_FILE_MAP:
        file_path = FUNCTION_TO_FILE_MAP[function_name]
        if os.path.exists(file_path):
            return file_path
    
    base_dir = "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker"
    
    # Check if it's one of the known files
    known_files = {
        "functions": os.path.join(base_dir, "functions.py"),
        "ai_insights_tasks": os.path.join(base_dir, "tasks", "ai_insights_tasks.py"),
        "keyword_extraction": os.path.join(base_dir, "tasks", "keyword_extraction.py"),
        "keyword_placement": os.path.join(base_dir, "tasks", "keyword_placement.py"),
        "competitor_insights": os.path.join(base_dir, "tasks", "competitor_insights.py"),
        "tracked_page_insights": os.path.join(base_dir, "tasks", "tracked_page_insights.py"),
        "page_performance": os.path.join(base_dir, "tasks", "page_performance.py"),
        "performance_metrics_insights": os.path.join(base_dir, "tasks", "performance_metrics_insights.py"),
        "analyze_page_snapshot": os.path.join(base_dir, "analyze_page_snapshot.py"),
    }
    
    if source_file_name in known_files:
        if os.path.exists(known_files[source_file_name]):
            return known_files[source_file_name]
    
    # Check potential paths
    potential_paths = [
        os.path.join(base_dir, f"{source_file_name}.py"),
        os.path.join(base_dir, "tasks", f"{source_file_name}.py"),
    ]
    
    for path in potential_paths:
        if os.path.exists(path):
            return path
    
    # Try with various transformations
    if source_file_name.endswith("_tasks"):
        # Remove _tasks suffix and check in the tasks directory
        base_name = source_file_name[:-6]
        path = os.path.join(base_dir, "tasks", f"{base_name}.py")
        if os.path.exists(path):
            return path
    
    # Check for process_* and generate_* functions in matching files
    if source_file_name.startswith("process_") or source_file_name.startswith("generate_"):
        # Assume it might be in ai_insights_tasks.py
        potential_files = [
            os.path.join(base_dir, "tasks", "ai_insights_tasks.py"),
            os.path.join(base_dir, "tasks", "performance_metrics_insights.py"),
            os.path.join(base_dir, "tasks", "tracked_page_insights.py"),
            os.path.join(base_dir, "tasks", "competitor_insights.py"),
        ]
        
        for file_path in potential_files:
            if os.path.exists(file_path):
                # Check if the function exists in this file
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    if re.search(rf'def\s+{source_file_name}\s*\(', content):
                        return file_path
    
    # Not found
    return None


def get_function_signature_and_params(function_code):
    """Extract the function signature and parameter information."""
    # Match the function definition line(s) until the opening brace of the function body
    # Handle both single line signatures like:
    #   async def func(a: int, b: str) -> None:
    # and multiline signatures like:
    #   async def func(
    #       a: int,
    #       b: str
    #   ) -> None:
    signature_match = re.search(r'(async\s+)?def\s+(\w+)\s*\((.*?)\)\s*(->.*?)?\s*:', function_code, re.DOTALL)
    
    if not signature_match:
        return None, None, None, None
    
    is_async = signature_match.group(1) or ''
    function_name = signature_match.group(2)
    params_text = signature_match.group(3)
    return_type = signature_match.group(4) or ''
    
    # Clean up the params text
    # Replace newlines and extra whitespace
    params_text = re.sub(r'\s+', ' ', params_text.strip())
    
    return is_async, function_name, params_text, return_type


def extract_imports(file_path):
    """Extract import statements from a file."""
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    imports = []
    in_multiline_import = False
    multiline_import = []
    
    # First pass: find all import statements
    for line in content.split('\n'):
        stripped = line.strip()
        if not in_multiline_import:
            if stripped.startswith('import ') or stripped.startswith('from '):
                if '(' in stripped and ')' not in stripped:
                    # Start of multiline import
                    in_multiline_import = True
                    multiline_import.append(line)
                else:
                    # Single line import
                    imports.append(line)
        else:
            multiline_import.append(line)
            if ')' in stripped:
                # End of multiline import
                in_multiline_import = False
                imports.append('\n'.join(multiline_import))
                multiline_import = []
    
    # Filter out duplicates and adjust relative imports if needed
    unique_imports = []
    for imp in imports:
        if imp not in unique_imports:
            # Adjust relative imports (those starting with "from .")
            if imp.strip().startswith('from .'):
                # We need to adjust the path based on the file location
                if '/tasks/' in file_path:
                    # Original file is in the tasks directory, adjust import
                    adjusted_imp = imp.replace('from .', 'from src.app.core.worker.tasks.')
                    unique_imports.append(adjusted_imp)
                else:
                    # Original file is in the worker directory, adjust import
                    adjusted_imp = imp.replace('from .', 'from src.app.core.worker.')
                    unique_imports.append(adjusted_imp)
            else:
                unique_imports.append(imp)
    
    return unique_imports


def remove_function_from_source(source_file, function_name):
    """Remove a function from the source file."""
    try:
        # Extract the function with line information
        function_code, start_line, function_lines, start_idx, end_idx = extract_function_from_source(source_file, function_name)
        
        if not function_code:
            print(f"  ⚠️ Could not find function {function_name} in {source_file} to remove")
            return False
        
        # Read the file
        with open(source_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # Remove the function
        del lines[start_idx:end_idx]
        
        # Write the file back
        with open(source_file, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        
        print(f"  ✅ Removed function {function_name} from {source_file}")
        return True
    except Exception as e:
        print(f"  ⚠️ Error removing function {function_name} from {source_file}: {e}")
        return False


def process_refactored_file(refactored_file):
    """Process a refactored file and update it with original function implementations."""
    print(f"Processing {refactored_file}...")
    
    with open(refactored_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Extract each function and its comment
    function_pattern = re.compile(r'(async\s+)?def\s+(\w+)\s*\(\*args,\s*\*\*kwargs\):\s*\n\s*#\s*(.*?)\n\s*pass\s*\n', re.DOTALL)
    matches = function_pattern.finditer(content)
    
    updated_content = content
    processed_source_files = set()  # Track unique source files for import extraction
    imported_functions = []  # Track functions that were successfully processed
    
    for match in matches:
        is_async = match.group(1) or ''
        function_name = match.group(2)
        comment_line = match.group(3)
        
        source_file_name = extract_source_filename(comment_line)
        
        if not source_file_name:
            print(f"  ⚠️ Could not extract source filename for {function_name} from comment: {comment_line}")
            # Check if it's the function name itself
            if function_name == "attach_missing_sections" or function_name == "process_all_ai_insights":
                source_file_name = function_name
            else:
                continue
        
        print(f"  Looking for function: {function_name} in {source_file_name}")
        
        # Get the full path to the source file
        source_file = get_source_file_path(source_file_name, function_name)
        
        if not source_file:
            # If function name matches the source_file_name (like process_all_ai_insights) try to find it
            if function_name == source_file_name:
                potential_files = [
                    os.path.join("/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks", f"{function_name}.py"),
                    os.path.join("/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks", "ai_insights_tasks.py"),
                ]
                for path in potential_files:
                    if os.path.exists(path):
                        source_file = path
                        break
            
            if not source_file:
                print(f"  ⚠️ Source file not found for {function_name} from {source_file_name}")
                continue
        
        print(f"  Found source file: {source_file}")
        processed_source_files.add(source_file)
        
        # Find the function in the source file
        function_code, start_line, _, _, _ = extract_function_from_source(source_file, function_name)
        
        if function_code:
            # Extract function signature information
            signature_info = get_function_signature_and_params(function_code)
            
            if signature_info:
                orig_is_async, _, _, _ = signature_info
                
                # Create the new signature preserving async/sync
                new_sig = f"{orig_is_async}def {function_name}(*args, **kwargs):"
                
                # Create the new function with proper signature and original body
                # Remove the original function signature and docstring from the copied code
                function_body = function_code
                sig_pattern = re.compile(r'^(async\s+)?def\s+\w+\s*\(.*?\)\s*(->.*?)?\s*:', re.DOTALL | re.MULTILINE)
                sig_match = sig_pattern.search(function_body)
                
                if sig_match:
                    # Remove the signature
                    function_body = function_body[sig_match.end():]
                    
                    # Check for docstring
                    docstring_pattern = re.compile(r'^\s*""".*?"""', re.DOTALL | re.MULTILINE)
                    docstring_match = docstring_pattern.search(function_body)
                    if docstring_match:
                        function_body = function_body[docstring_match.end():]
                    
                    # Construct the final function with new signature and reference comment
                    replacement = f"{new_sig}\n    # Original {function_name} from {os.path.basename(source_file)} (Line {start_line}){function_body}"
                    
                    # Find the placeholder function in the refactored file
                    placeholder_pattern = re.compile(rf'(async\s+)?def\s+{function_name}\s*\(\*args,\s*\*\*kwargs\):\s*\n\s*#.*?\n\s*pass\s*\n', re.DOTALL)
                    updated_content = placeholder_pattern.sub(replacement, updated_content)
                    
                    print(f"  ✅ Updated function {function_name} (from line {start_line} in {source_file})")
                    imported_functions.append((function_name, source_file))
                else:
                    print(f"  ⚠️ Could not process function signature for {function_name}")
            else:
                print(f"  ⚠️ Could not extract function signature for {function_name}")
        else:
            print(f"  ⚠️ Could not find function {function_name} in {source_file}")
    
    # Extract imports from all source files and add them to the refactored file
    all_imports = []
    for source_file in processed_source_files:
        imports = extract_imports(source_file)
        all_imports.extend(imports)
    
    # Deduplicate imports
    unique_imports = []
    for imp in all_imports:
        if imp not in unique_imports:
            unique_imports.append(imp)
    
    # Add the imports at the top of the file after the module docstring
    if unique_imports:
        # Find the module docstring
        docstring_pattern = re.compile(r'^""".*?"""', re.DOTALL)
        docstring_match = docstring_pattern.search(updated_content)
        
        if docstring_match:
            # Insert imports after the docstring
            imports_text = "\n".join(unique_imports) + "\n\n"
            updated_content = updated_content[:docstring_match.end()] + "\n\n" + imports_text + updated_content[docstring_match.end():].lstrip()
        else:
            # No docstring, add imports at the top
            imports_text = "\n".join(unique_imports) + "\n\n"
            updated_content = imports_text + updated_content
        
        print(f"  ✅ Added {len(unique_imports)} import statements to {refactored_file}")
    
    # Write the updated content back to the file
    with open(refactored_file, 'w', encoding='utf-8') as f:
        f.write(updated_content)
    
    # Remove functions from original files
    for function_name, source_file in imported_functions:
        remove_function_from_source(source_file, function_name)


def main():
    """Main entry point of the script."""
    print("Starting task refactoring process...")
    
    # Find all refactored Python files
    refactored_dir = "/Users/danialt/Projects/DigitalLoop/az-ai-marketing-suite/backend/src/app/core/worker/tasks_refactored"
    refactored_files = glob.glob(os.path.join(refactored_dir, "*.py"))
    
    # Exclude __init__.py
    refactored_files = [f for f in refactored_files if not os.path.basename(f).startswith('__')]
    
    for refactored_file in refactored_files:
        process_refactored_file(refactored_file)
    
    print("Task refactoring completed!")


if __name__ == "__main__":
    main() 