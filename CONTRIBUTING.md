# Contributing to Photos S3 Archive

Thank you for your interest in contributing! This document provides guidelines and instructions for contributing to the project.

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/yourusername/photos-s3-archive.git
   cd photos-s3-archive
   ```
3. **Create a branch** for your changes:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Development Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   pip install -e .
   ```

2. **Run tests** to ensure everything works:
   ```bash
   pytest
   ```

## Making Changes

- Follow the existing code style (PEP 8)
- Add type hints where appropriate
- Write docstrings for new functions and classes
- Add tests for new functionality
- Update documentation as needed

## Testing

- Write tests for new features
- Ensure all existing tests pass
- Aim for good test coverage

Run tests with:
```bash
pytest
pytest --cov=photos_archive --cov-report=html
```

## Code Style

- Use Python 3.9+ features
- Follow PEP 8 style guide
- Use type hints
- Keep functions focused and small
- Add meaningful comments where needed

## Commit Messages

Write clear, descriptive commit messages:
- Use present tense ("Add feature" not "Added feature")
- Be specific about what changed
- Reference issues when applicable

Example:
```
Add support for custom snapshot IDs

Allow users to specify custom snapshot IDs via --snapshot-id flag
instead of always using timestamp-based IDs.
```

## Pull Request Process

1. **Update documentation** if needed
2. **Ensure tests pass** and add new tests for your changes
3. **Update CHANGELOG.md** if applicable
4. **Push to your fork** and create a Pull Request
5. **Describe your changes** clearly in the PR description

## Reporting Issues

When reporting issues, please include:
- macOS version
- Python version
- Steps to reproduce
- Expected vs actual behavior
- Error messages or logs (if applicable)

## Questions?

Feel free to open an issue for questions or discussions about the project.
