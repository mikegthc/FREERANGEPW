#!/usr/bin/env python3
"""Test runner script for the AI Marketing Suite backend."""

import os
import subprocess
import sys
from pathlib import Path


def check_prerequisites():
    """Check if prerequisites are met."""
    print("Checking prerequisites...")

    # Check if PostgreSQL is accessible
    try:
        import psycopg2

        conn = psycopg2.connect(
            host=os.getenv("POSTGRES_SERVER", "localhost"),
            port=os.getenv("POSTGRES_PORT", "5432"),
            user=os.getenv("POSTGRES_USER", "postgres"),
            password=os.getenv("POSTGRES_PASSWORD", "password"),
            database="postgres",
        )
        conn.close()
        print("✓ PostgreSQL connection successful")
    except Exception as e:
        print(f"✗ PostgreSQL connection failed: {e}")
        print("Please ensure PostgreSQL is running and credentials are correct")
        return False

    # Check if we're in the right directory
    if not (Path.cwd() / "pyproject.toml").exists():
        print("✗ Please run this script from the backend directory")
        return False

    print("✓ All prerequisites met")
    return True


def run_tests(test_args=None):
    """Run the test suite."""
    if not check_prerequisites():
        sys.exit(1)

    # Set test environment variables
    env = os.environ.copy()
    env.update({"MOCK_API": "true", "DB_ECHO_LOG": "false", "ENVIRONMENT": "test"})

    # Build pytest command
    cmd = ["python", "-m", "pytest"]

    if test_args:
        cmd.extend(test_args)
    else:
        # Default test arguments
        cmd.extend(["-v", "--tb=short", "--color=yes", "tests/"])

    print(f"Running command: {' '.join(cmd)}")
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


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="Run AI Marketing Suite tests")
    parser.add_argument("test_args", nargs="*", help="Arguments to pass to pytest")
    parser.add_argument(
        "--quick", action="store_true", help="Run quick tests only (skip slow tests)"
    )
    parser.add_argument("--unit", action="store_true", help="Run unit tests only")
    parser.add_argument(
        "--integration", action="store_true", help="Run integration tests only"
    )
    parser.add_argument("--api", action="store_true", help="Run API tests only")

    args = parser.parse_args()

    test_args = list(args.test_args)

    # Add marker-based filtering
    if args.quick:
        test_args.extend(["-m", "not slow"])
    elif args.unit:
        test_args.extend(["-m", "unit"])
    elif args.integration:
        test_args.extend(["-m", "integration"])
    elif args.api:
        test_args.extend(["-m", "api"])

    return run_tests(test_args)


if __name__ == "__main__":
    sys.exit(main())
