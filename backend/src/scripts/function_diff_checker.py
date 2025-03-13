#!/usr/bin/env python3
import os
import re
import subprocess
import ast
import difflib
from collections import defaultdict
import argparse
import json
from typing import Dict, List, Tuple, Set, Optional
from datetime import datetime


def extract_functions_from_file(file_content: str) -> Dict[str, Tuple[ast.FunctionDef, str, List[str]]]:
    """
    Extract all function definitions from a file, including async functions and class methods.
    
    Returns:
        Dict with function names as keys and tuple of (ast node, function text, decorators) as values
    """
    functions = {}
    try:
        tree = ast.parse(file_content)
        
        # Helper function to process function nodes
        def process_function(node, class_name=None):
            # Get function source lines
            func_lines = file_content.splitlines()[node.lineno-1:node.end_lineno]
            
            # Extract decorator lines that appear before the function
            decorator_lines = []
            if hasattr(node, 'decorator_list') and node.decorator_list:
                # Find decorator lines in the source
                line_idx = node.lineno - 2  # Start from the line before the function def
                while line_idx >= 0:
                    line = file_content.splitlines()[line_idx].strip()
                    if line.startswith('@'):
                        decorator_lines.insert(0, line)
                        line_idx -= 1
                    else:
                        break
            
            # Adjust indentation of the first line
            first_line_indent = len(func_lines[0]) - len(func_lines[0].lstrip())
            func_text = '\n'.join([line[first_line_indent:] for line in func_lines])
            
            # Extract decorator objects
            decorator_objs = []
            if hasattr(node, 'decorator_list'):
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Name):
                        decorator_objs.append(f"@{decorator.func.id}")
                    elif isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute):
                        # Handle cases like @some.decorator
                        parts = []
                        current = decorator.func
                        while isinstance(current, ast.Attribute):
                            parts.insert(0, current.attr)
                            current = current.value
                        if isinstance(current, ast.Name):
                            parts.insert(0, current.id)
                        decorator_objs.append(f"@{'.'.join(parts)}")
                    elif isinstance(decorator, ast.Name):
                        decorator_objs.append(f"@{decorator.id}")
                    elif isinstance(decorator, ast.Attribute):
                        # Handle cases like @module.decorator
                        parts = []
                        current = decorator
                        while isinstance(current, ast.Attribute):
                            parts.insert(0, current.attr)
                            current = current.value
                        if isinstance(current, ast.Name):
                            parts.insert(0, current.id)
                        decorator_objs.append(f"@{'.'.join(parts)}")
            
            # Create a qualified name for the function (class.method if it's a method)
            qualified_name = f"{class_name}.{node.name}" if class_name else node.name
            
            # Check if it's an async function
            is_async = isinstance(node, ast.AsyncFunctionDef)
            
            # Include both the decorator objects and the actual decorator lines
            functions[qualified_name] = (node, func_text, decorator_objs + decorator_lines, is_async)
        
        # Process all functions in the file
        for node in ast.walk(tree):
            # Handle regular functions and async functions
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Skip methods as they'll be handled with their class context
                if not any(isinstance(parent, ast.ClassDef) for parent in ast.iter_child_nodes(tree) if hasattr(parent, 'body') and node in parent.body):
                    process_function(node)
            
            # Handle class methods
            elif isinstance(node, ast.ClassDef):
                class_name = node.name
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        process_function(item, class_name)
                        
    except SyntaxError as e:
        print(f"Syntax error in file: {e}")
    
    return functions


def get_all_python_files(directory: str) -> List[str]:
    """Get all Python files in a directory recursively."""
    python_files = []
    for root, _, files in os.walk(directory):
        for file in files:
            if file.endswith('.py'):
                python_files.append(os.path.join(root, file))
    return python_files


def get_git_file_content(branch: str, file_path: str) -> Optional[str]:
    """Get file content from a specific git branch."""
    try:
        result = subprocess.run(
            ['git', 'show', f'{branch}:{file_path}'],
            capture_output=True, text=True, check=True
        )
        return result.stdout
    except subprocess.CalledProcessError:
        # File might not exist in this branch
        return None


def extract_all_functions_from_branch(branch: str, directory: str) -> Dict[str, Tuple[str, str, List[str], bool]]:
    """
    Extract all functions from a specific branch and directory.
    
    Returns:
        Dict with function names as keys and tuple of (file_path, function_text, decorators, is_async) as values
    """
    all_functions = {}
    
    # Get files from the branch
    try:
        # Get all files in the specified directory for the branch
        files_cmd = subprocess.run(
            ['git', 'ls-tree', '-r', '--name-only', branch, directory],
            capture_output=True, text=True, check=True
        )
        files = [f for f in files_cmd.stdout.splitlines() if f.endswith('.py')]
    except subprocess.CalledProcessError:
        print(f"Error listing files in {directory} on branch {branch}")
        return all_functions
    
    for file_path in files:
        content = get_git_file_content(branch, file_path)
        if not content:
            continue
        
        try:
            functions = extract_functions_from_file(content)
            for func_name, (node, func_text, decorators, is_async) in functions.items():
                all_functions[func_name] = (file_path, func_text, decorators, is_async)
        except Exception as e:
            print(f"Error processing {file_path}: {e}")
    
    return all_functions


def normalize_function_text(text: str) -> str:
    """Normalize function text to ignore irrelevant differences."""
    # Remove comments
    text = re.sub(r'#.*$', '', text, flags=re.MULTILINE)
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def compare_functions(branch1_functions: Dict[str, Tuple[str, str, List[str], bool]], 
                     branch2_functions: Dict[str, Tuple[str, str, List[str], bool]]) -> Dict:
    """
    Compare functions between two branches.
    
    Returns:
        Dict with comparison results
    """
    results = {
        "only_in_branch1": [],
        "only_in_branch2": [],
        "moved": [],
        "modified": [],
        "decorator_changed": [],
        "identical": [],
    }
    
    # Find functions only in branch1
    for func_name in branch1_functions:
        if func_name not in branch2_functions:
            file_path, func_text, decorators, is_async = branch1_functions[func_name]
            results["only_in_branch1"].append({
                "name": func_name,
                "file": file_path,
                "decorators": decorators,
                "content": func_text,
                "is_async": is_async
            })
    
    # Find functions only in branch2
    for func_name in branch2_functions:
        if func_name not in branch1_functions:
            file_path, func_text, decorators, is_async = branch2_functions[func_name]
            results["only_in_branch2"].append({
                "name": func_name,
                "file": file_path,
                "decorators": decorators,
                "content": func_text,
                "is_async": is_async
            })
    
    # Compare functions that exist in both branches
    for func_name in set(branch1_functions.keys()) & set(branch2_functions.keys()):
        file1, text1, decorators1, is_async1 = branch1_functions[func_name]
        file2, text2, decorators2, is_async2 = branch2_functions[func_name]
        
        # Check if decorators changed
        decorators_changed = sorted(decorators1) != sorted(decorators2)
        
        # Check if function was moved to a different file
        file_moved = file1 != file2
        
        # Check if async status changed
        async_changed = is_async1 != is_async2
        
        # Check if function content changed
        norm_text1 = normalize_function_text(text1)
        norm_text2 = normalize_function_text(text2)
        content_changed = norm_text1 != norm_text2
        
        # Always generate diff for better visualization, even if content is identical
        diff = list(difflib.unified_diff(
            text1.splitlines(),
            text2.splitlines(),
            lineterm='',
            fromfile=f"{file1}",
            tofile=f"{file2}",
            n=3
        ))
        
        if decorators_changed and not content_changed and not async_changed:
            # Only decorators changed
            results["decorator_changed"].append({
                "name": func_name,
                "file1": file1,
                "file2": file2,
                "decorators1": decorators1,
                "decorators2": decorators2,
                "moved": file_moved,
                "content1": text1,
                "content2": text2,
                "diff": diff,
                "is_async1": is_async1,
                "is_async2": is_async2
            })
        elif content_changed or async_changed:
            # Content or async status changed
            results["modified"].append({
                "name": func_name,
                "file1": file1,
                "file2": file2,
                "diff": diff,
                "decorators1": decorators1,
                "decorators2": decorators2,
                "decorators_changed": decorators_changed,
                "moved": file_moved,
                "content1": text1,
                "content2": text2,
                "is_async1": is_async1,
                "is_async2": is_async2,
                "async_changed": async_changed
            })
        elif file_moved:
            # Only moved, no content or decorator changes
            results["moved"].append({
                "name": func_name,
                "from_file": file1,
                "to_file": file2,
                "decorators": decorators1,
                "content": text1,
                "diff": diff,
                "is_async": is_async1
            })
        else:
            # Identical
            results["identical"].append({
                "name": func_name,
                "file": file1,
                "decorators": decorators1,
                "content": text1,
                "is_async": is_async1
            })
    
    return results


def print_results(results: Dict, branch1: str, branch2: str, output_file: str = None, 
                 json_output: str = None, markdown_output: str = None) -> None:
    """Print comparison results in a readable format and optionally save to file."""
    output = []
    markdown = []
    
    # Count async functions
    async_count_branch1 = sum(1 for category in ["only_in_branch1", "moved", "modified", "decorator_changed", "identical"] 
                             for func in results.get(category, []) 
                             if category == "only_in_branch1" and func.get("is_async", False) or
                                category == "moved" and func.get("is_async", False) or
                                category == "modified" and func.get("is_async1", False) or
                                category == "decorator_changed" and func.get("is_async1", False) or
                                category == "identical" and func.get("is_async", False))
    
    async_count_branch2 = sum(1 for category in ["only_in_branch2", "moved", "modified", "decorator_changed", "identical"] 
                             for func in results.get(category, []) 
                             if category == "only_in_branch2" and func.get("is_async", False) or
                                category == "moved" and func.get("is_async", False) or
                                category == "modified" and func.get("is_async2", False) or
                                category == "decorator_changed" and func.get("is_async2", False) or
                                category == "identical" and func.get("is_async", False))
    
    # Plain text output
    header = f"\n{'-'*80}\nFUNCTION COMPARISON BETWEEN {branch1} AND {branch2}\n{'-'*80}\n"
    output.append(header)
    
    summary = f"SUMMARY:\n"
    summary += f"  Functions only in {branch1}: {len(results['only_in_branch1'])}\n"
    summary += f"  Functions only in {branch2}: {len(results['only_in_branch2'])}\n"
    summary += f"  Functions moved between files: {len(results['moved'])}\n"
    summary += f"  Functions with decorator changes: {len(results['decorator_changed'])}\n"
    summary += f"  Functions modified: {len(results['modified'])}\n"
    summary += f"  Functions identical: {len(results['identical'])}\n"
    summary += f"  Async functions in {branch1}: {async_count_branch1}\n"
    summary += f"  Async functions in {branch2}: {async_count_branch2}\n"
    summary += f"{'-'*80}\n"
    output.append(summary)
    
    # Markdown output
    markdown.append(f"# Function Comparison Between `{branch1}` and `{branch2}`\n")
    
    markdown.append("## Summary\n")
    markdown.append(f"- Functions only in `{branch1}`: {len(results['only_in_branch1'])}")
    markdown.append(f"- Functions only in `{branch2}`: {len(results['only_in_branch2'])}")
    markdown.append(f"- Functions moved between files: {len(results['moved'])}")
    markdown.append(f"- Functions with decorator changes: {len(results['decorator_changed'])}")
    markdown.append(f"- Functions modified: {len(results['modified'])}")
    markdown.append(f"- Functions identical: {len(results['identical'])}")
    markdown.append(f"- Async functions in `{branch1}`: {async_count_branch1}")
    markdown.append(f"- Async functions in `{branch2}`: {async_count_branch2}\n")
    
    # Functions only in branch1
    if results["only_in_branch1"]:
        branch1_only = f"\nFUNCTIONS ONLY IN {branch1}:\n"
        for func in results["only_in_branch1"]:
            decorators_str = ", ".join(func['decorators']) if func['decorators'] else "None"
            async_str = "async " if func['is_async'] else ""
            branch1_only += f"  - {async_str}{func['name']} in {func['file']} (Decorators: {decorators_str})\n"
        output.append(branch1_only)
        
        markdown.append(f"## Functions Only in `{branch1}`\n")
        for func in results["only_in_branch1"]:
            async_str = "async " if func['is_async'] else ""
            markdown.append(f"### `{async_str}{func['name']}`")
            markdown.append(f"- **File**: `{func['file']}`")
            if func['decorators']:
                markdown.append("- **Decorators**:")
                for decorator in func['decorators']:
                    markdown.append(f"  - `{decorator}`")
            else:
                markdown.append("- **Decorators**: None")
            
            # Add function content
            markdown.append("- **Content**:")
            markdown.append("```python")
            markdown.append(func['content'])
            markdown.append("```")
            markdown.append("")
    
    # Functions only in branch2
    if results["only_in_branch2"]:
        branch2_only = f"\nFUNCTIONS ONLY IN {branch2}:\n"
        for func in results["only_in_branch2"]:
            decorators_str = ", ".join(func['decorators']) if func['decorators'] else "None"
            async_str = "async " if func['is_async'] else ""
            branch2_only += f"  - {async_str}{func['name']} in {func['file']} (Decorators: {decorators_str})\n"
        output.append(branch2_only)
        
        markdown.append(f"## Functions Only in `{branch2}`\n")
        for func in results["only_in_branch2"]:
            async_str = "async " if func['is_async'] else ""
            markdown.append(f"### `{async_str}{func['name']}`")
            markdown.append(f"- **File**: `{func['file']}`")
            if func['decorators']:
                markdown.append("- **Decorators**:")
                for decorator in func['decorators']:
                    markdown.append(f"  - `{decorator}`")
            else:
                markdown.append("- **Decorators**: None")
            
            # Add function content
            markdown.append("- **Content**:")
            markdown.append("```python")
            markdown.append(func['content'])
            markdown.append("```")
            markdown.append("")
    
    # Functions moved
    if results["moved"]:
        moved = f"\nFUNCTIONS MOVED (NO CONTENT CHANGES):\n"
        for func in results["moved"]:
            decorators_str = ", ".join(func['decorators']) if func['decorators'] else "None"
            async_str = "async " if func['is_async'] else ""
            moved += f"  - {async_str}{func['name']}:\n"
            moved += f"    From: {func['from_file']}\n"
            moved += f"    To:   {func['to_file']}\n"
            moved += f"    Decorators: {decorators_str}\n"
        output.append(moved)
        
        markdown.append("## Functions Moved (No Content Changes)\n")
        for func in results["moved"]:
            async_str = "async " if func['is_async'] else ""
            markdown.append(f"### `{async_str}{func['name']}`")
            markdown.append(f"- **From**: `{func['from_file']}`")
            markdown.append(f"- **To**: `{func['to_file']}`")
            if func['decorators']:
                markdown.append("- **Decorators**:")
                for decorator in func['decorators']:
                    markdown.append(f"  - `{decorator}`")
            else:
                markdown.append("- **Decorators**: None")
            
            # Add function content
            markdown.append("- **Content**:")
            markdown.append("```python")
            markdown.append(func['content'])
            markdown.append("```")
            
            # Add diff for verification
            if func['diff']:
                markdown.append("- **Diff** (should be minimal):")
                markdown.append("```diff")
                for line in func["diff"]:
                    markdown.append(line)
                markdown.append("```")
            markdown.append("")
    
    # Functions with decorator changes
    if results["decorator_changed"]:
        decorator_changed = f"\nFUNCTIONS WITH DECORATOR CHANGES (NO CONTENT CHANGES):\n"
        for func in results["decorator_changed"]:
            async_str1 = "async " if func['is_async1'] else ""
            async_str2 = "async " if func['is_async2'] else ""
            decorator_changed += f"  - {async_str1}{func['name']}:\n"
            if func['moved']:
                decorator_changed += f"    In {branch1}: {func['file1']}\n"
                decorator_changed += f"    In {branch2}: {func['file2']}\n"
            else:
                decorator_changed += f"    File: {func['file1']}\n"
            
            decorators1_str = ", ".join(func['decorators1']) if func['decorators1'] else "None"
            decorators2_str = ", ".join(func['decorators2']) if func['decorators2'] else "None"
            decorator_changed += f"    Decorators in {branch1}: {decorators1_str}\n"
            decorator_changed += f"    Decorators in {branch2}: {decorators2_str}\n"
        output.append(decorator_changed)
        
        markdown.append("## Functions With Decorator Changes (No Content Changes)\n")
        for func in results["decorator_changed"]:
            async_str1 = "async " if func['is_async1'] else ""
            async_str2 = "async " if func['is_async2'] else ""
            markdown.append(f"### `{async_str1}{func['name']}`")
            if func['moved']:
                markdown.append(f"- **In `{branch1}`**: `{func['file1']}`")
                markdown.append(f"- **In `{branch2}`**: `{func['file2']}`")
            else:
                markdown.append(f"- **File**: `{func['file1']}`")
            
            markdown.append(f"- **Decorators in `{branch1}`**:")
            if func['decorators1']:
                for decorator in func['decorators1']:
                    markdown.append(f"  - `{decorator}`")
            else:
                markdown.append("  - None")
                
            markdown.append(f"- **Decorators in `{branch2}`**:")
            if func['decorators2']:
                for decorator in func['decorators2']:
                    markdown.append(f"  - `{decorator}`")
            else:
                markdown.append("  - None")
            
            # Add function content comparison
            markdown.append(f"- **Content in `{branch1}`**:")
            markdown.append("```python")
            markdown.append(func['content1'])
            markdown.append("```")
            
            markdown.append(f"- **Content in `{branch2}`**:")
            markdown.append("```python")
            markdown.append(func['content2'])
            markdown.append("```")
            
            # Add diff for verification
            if func['diff']:
                markdown.append("- **Diff** (should only show decorator changes):")
                markdown.append("```diff")
                for line in func["diff"]:
                    markdown.append(line)
                markdown.append("```")
            markdown.append("")
    
    # Functions modified
    if results["modified"]:
        modified = f"\nFUNCTIONS MODIFIED:\n"
        for func in results["modified"]:
            async_str1 = "async " if func['is_async1'] else ""
            async_str2 = "async " if func['is_async2'] else ""
            modified += f"  - {async_str1}{func['name']}:\n"
            if func['moved']:
                modified += f"    In {branch1}: {func['file1']}\n"
                modified += f"    In {branch2}: {func['file2']}\n"
            else:
                modified += f"    File: {func['file1']}\n"
            
            if func['async_changed']:
                modified += f"    Async in {branch1}: {func['is_async1']}\n"
                modified += f"    Async in {branch2}: {func['is_async2']}\n"
            
            if func['decorators_changed']:
                decorators1_str = ", ".join(func['decorators1']) if func['decorators1'] else "None"
                decorators2_str = ", ".join(func['decorators2']) if func['decorators2'] else "None"
                modified += f"    Decorators in {branch1}: {decorators1_str}\n"
                modified += f"    Decorators in {branch2}: {decorators2_str}\n"
            
            modified += f"    Diff:\n"
            for line in func["diff"]:
                modified += f"      {line}\n"
            modified += "\n"
        output.append(modified)
        
        markdown.append("## Functions Modified\n")
        for func in results["modified"]:
            async_str1 = "async " if func['is_async1'] else ""
            async_str2 = "async " if func['is_async2'] else ""
            markdown.append(f"### `{async_str1}{func['name']}`")
            if func['moved']:
                markdown.append(f"- **In `{branch1}`**: `{func['file1']}`")
                markdown.append(f"- **In `{branch2}`**: `{func['file2']}`")
            else:
                markdown.append(f"- **File**: `{func['file1']}`")
            
            if func['async_changed']:
                markdown.append(f"- **Async in `{branch1}`**: {func['is_async1']}")
                markdown.append(f"- **Async in `{branch2}`**: {func['is_async2']}")
            
            if func['decorators_changed']:
                markdown.append(f"- **Decorators in `{branch1}`**:")
                if func['decorators1']:
                    for decorator in func['decorators1']:
                        markdown.append(f"  - `{decorator}`")
                else:
                    markdown.append("  - None")
                    
                markdown.append(f"- **Decorators in `{branch2}`**:")
                if func['decorators2']:
                    for decorator in func['decorators2']:
                        markdown.append(f"  - `{decorator}`")
                else:
                    markdown.append("  - None")
            
            # Add complete function content for both versions
            markdown.append(f"- **Content in `{branch1}`**:")
            markdown.append("```python")
            markdown.append(func['content1'])
            markdown.append("```")
            
            markdown.append(f"- **Content in `{branch2}`**:")
            markdown.append("```python")
            markdown.append(func['content2'])
            markdown.append("```")
            
            # Add diff
            markdown.append("- **Diff**:")
            markdown.append("```diff")
            for line in func["diff"]:
                markdown.append(line)
            markdown.append("```")
            markdown.append("")
    
    # Functions identical
    if results["identical"]:
        identical = f"\nFUNCTIONS IDENTICAL:\n"
        for func in results["identical"]:
            decorators_str = ", ".join(func['decorators']) if func['decorators'] else "None"
            async_str = "async " if func['is_async'] else ""
            identical += f"  - {async_str}{func['name']} in {func['file']} (Decorators: {decorators_str})\n"
        output.append(identical)
        
        markdown.append("## Functions Identical\n")
        for func in results["identical"]:
            async_str = "async " if func['is_async'] else ""
            markdown.append(f"### `{async_str}{func['name']}`")
            markdown.append(f"- **File**: `{func['file']}`")
            if func['decorators']:
                markdown.append("- **Decorators**:")
                for decorator in func['decorators']:
                    markdown.append(f"  - `{decorator}`")
            else:
                markdown.append("- **Decorators**: None")
            
            # Add function content
            markdown.append("- **Content**:")
            markdown.append("```python")
            markdown.append(func['content'])
            markdown.append("```")
            markdown.append("")
    
    # Print to console
    for section in output:
        print(section, end='')
    
    # Save to text file if specified
    if output_file:
        with open(output_file, 'w') as f:
            for section in output:
                f.write(section)
        print(f"\nResults saved to {output_file}")
    
    # Save to markdown file if specified
    if markdown_output:
        with open(markdown_output, 'w') as f:
            f.write('\n'.join(markdown))
        print(f"Markdown results saved to {markdown_output}")
    
    # Save to JSON file if specified
    if json_output:
        # Create a more structured JSON representation
        json_data = {
            "summary": {
                "only_in_branch1": len(results['only_in_branch1']),
                "only_in_branch2": len(results['only_in_branch2']),
                "moved": len(results['moved']),
                "decorator_changed": len(results['decorator_changed']),
                "modified": len(results['modified']),
                "identical": len(results['identical']),
                "async_in_branch1": async_count_branch1,
                "async_in_branch2": async_count_branch2,
                "total_branch1": len(results['only_in_branch1']) + len(results['moved']) + 
                                len(results['decorator_changed']) + len(results['modified']) + len(results['identical']),
                "total_branch2": len(results['only_in_branch2']) + len(results['moved']) + 
                                len(results['decorator_changed']) + len(results['modified']) + len(results['identical']),
            },
            "details": results
        }
        
        with open(json_output, 'w') as f:
            json.dump(json_data, f, indent=2)
        print(f"JSON results saved to {json_output}")


def main():
    parser = argparse.ArgumentParser(description='Compare functions between git branches')
    parser.add_argument('--branch1', default='develop', help='First branch name (default: develop)')
    parser.add_argument('--branch2', default='feature/split_functions_attempt_3', help='Second branch name')
    parser.add_argument('--directory', default='backend/src/app/core/worker', help='Directory to analyze')
    parser.add_argument('--output', help='Output file to save results (optional, defaults to no text output)')
    parser.add_argument('--json', help='JSON output file to save results for programmatic analysis (optional)')
    parser.add_argument('--markdown', default='function_comparison.md', help='Markdown output file to save results (default: function_comparison.md)')
    parser.add_argument('--no-markdown', action='store_true', help='Disable markdown output')
    
    args = parser.parse_args()
    
    # Generate default output filename if not provided but output is requested
    output_file = args.output
    if args.output is True or args.output == '':
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        # Replace forward slashes with underscores to avoid directory path issues
        safe_branch1 = args.branch1.replace('/', '_')
        safe_branch2 = args.branch2.replace('/', '_')
        output_file = f"function_diff_{safe_branch1}_vs_{safe_branch2}_{timestamp}.txt"
    
    # Generate default JSON filename if not provided but JSON output requested
    json_output = args.json
    if args.json is True or args.json == '':
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_branch1 = args.branch1.replace('/', '_')
        safe_branch2 = args.branch2.replace('/', '_')
        json_output = f"function_diff_{safe_branch1}_vs_{safe_branch2}_{timestamp}.json"
    
    # Set markdown output to None if --no-markdown is specified
    markdown_output = None if args.no_markdown else args.markdown
    
    print(f"Analyzing functions in {args.directory}...")
    print(f"Extracting functions from {args.branch1}...")
    branch1_functions = extract_all_functions_from_branch(args.branch1, args.directory)
    
    print(f"Extracting functions from {args.branch2}...")
    branch2_functions = extract_all_functions_from_branch(args.branch2, args.directory)
    
    print(f"Found {len(branch1_functions)} functions in {args.branch1}")
    print(f"Found {len(branch2_functions)} functions in {args.branch2}")
    
    results = compare_functions(branch1_functions, branch2_functions)
    print_results(results, args.branch1, args.branch2, output_file, json_output, markdown_output)


if __name__ == "__main__":
    main() 