import re
from .tracker import ChangeTracker

class WhitespaceNormalizer:
    @staticmethod
    def normalize(text: str, tracker: ChangeTracker) -> str:
        """
        Normalize obvious whitespace artifacts like multiple spaces in a row.
        Preserves Markdown indentation, Lists, Tables, Code blocks.
        """
        lines = text.split('\n')
        normalized_lines = []
        
        in_code_block = False
        in_table = False
        in_front_matter = False
        
        for i, line in enumerate(lines):
            # State tracking
            if line.startswith("```"):
                in_code_block = not in_code_block
            if i == 0 and line.strip() == "---":
                in_front_matter = True
            elif in_front_matter and line.strip() == "---":
                in_front_matter = False
                
            is_table_row = bool(re.match(r'^\s*\|.*\|', line))
            if is_table_row:
                in_table = True
            elif in_table and line.strip() == "":
                in_table = False
                
            # If in protected block, keep original
            if in_code_block or in_front_matter or in_table:
                normalized_lines.append(line)
                continue
                
            # Normalize whitespace: collapse multiple spaces to 1, but preserve leading/trailing indentation
            stripped = line.lstrip()
            indent = line[:len(line) - len(stripped)]
            
            # Collapse multiple spaces inside the line (but preserve list markers spacing)
            # Find instances of 2+ spaces that are not at the beginning of the line
            if "  " in stripped:
                new_stripped = re.sub(r'[ \t]{2,}', ' ', stripped)
                if new_stripped != stripped:
                    tracker.add_change(
                        change_type="WHITESPACE_NORMALIZATION",
                        before=stripped,
                        after=new_stripped,
                        rule="COLLAPSE_SPACES",
                        confidence=1.0
                    )
                stripped = new_stripped
                
            normalized_lines.append(indent + stripped)
            
        return '\n'.join(normalized_lines)
