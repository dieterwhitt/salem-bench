# Coding conventions

- Start python files with the author's name and the file's creation date
- Keep code simple and check only reasonable edge cases
- Aim for lines under 85 characters
- Write code comments in lowercase. never add ponytail: comments
- Use one space before same-line comments, move comments above lines if
  keeping them inline would push the line past 85 characters
- Use commas instead of semicolons in code comments
- Omit periods at teh end of code comments unless another sentence follows
- Explain critical if/else branches with short comments inside the branches
- Document instance fields in `__init__`, inline when they fit
- Give helper functions and methods concise docstrings
- Annotate collections, non-primitive locals, and unclear inferred types
- Use `NamedTuple` or a dataclass for structured records, especially in collections.
  Avoid raw positional tuples for those records
- Do not use en dashes in comments, documentation, or responses.
