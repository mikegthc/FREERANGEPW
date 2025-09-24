#!/usr/bin/env python3
"""Basic test runner that works without PostgreSQL."""

import os
import subprocess
import sys
from pathlib import Path


def run_basic_tests():
    """Run basic tests that don't require PostgreSQL."""

    # Set test environment variables
    env = os.environ.copy()
    env.update({"MOCK_API": "true", "DB_ECHO_LOG": "false", "ENVIRONMENT": "test"})

    # Build pytest command for basic tests only
    cmd = [
        "python",
        "-m",
        "pytest",
        "-v",
        "--tb=short",
        "--color=yes",
        "tests/test_basic_setup.py",
        "-m",
        "not slow",  # Skip slow tests
    ]

    print("Running basic tests (no database required)...")
    print(f"Command: {' '.join(cmd)}")
    print("-" * 50)

    try:
        result = subprocess.run(cmd, env=env, check=False)
        return result.returncode
    except KeyboardInterrupt:
        print("\nTest run interrupted by user")
        return 1
    except Exception as e:
        print(f"Error running tests: {e}")
        return 1


def check_setup():
    """Check if basic setup is working."""
    print("Checking basic setup...")

    # Check if we're in the right directory
    if not (Path.cwd() / "pyproject.toml").exists():
        print("✗ Please run this script from the backend directory")
        return False

    # Check if pytest is available
    try:
        import pytest

        print("✓ pytest available")
    except ImportError:
        print("✗ pytest not available")
        return False

    # Check if test files exist
    if not (Path.cwd() / "tests" / "test_basic_setup.py").exists():
        print("✗ Basic test file not found")
        return False

    print("✓ Basic setup looks good")
    return True


def main():
    """Main entry point."""
    if not check_setup():
        sys.exit(1)

    return run_basic_tests()


if __name__ == "__main__":
    sys.exit(main())
