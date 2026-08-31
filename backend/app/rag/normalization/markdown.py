import re
from .tracker import ChangeTracker

class MarkdownNormalizer:
    @staticmethod
    def normalize(text: str, tracker: ChangeTracker) -> str:
        """
        Fixes malformed extraction headings.
        Example: `**## QUY TRÌNH**` -> `## QUY TRÌNH`
        """
        lines = text.split('\n')
        normalized_lines = []
        
        # Pattern: optional whitespace, exactly `**`, exactly `#` (1-6 times), space, text, exactly `**`
        # e.g., **## Heading**
        malformed_heading_pattern = re.compile(r'^(\s*)\*\*(\s*#{1,6}\s+.*?)\*\*\s*$')
        
        for line in lines:
            match = malformed_heading_pattern.match(line)
            if match:
                # Group 1 is leading whitespace, Group 2 is the actual heading (e.g. `## Heading`)
                original = line
                repaired = match.group(1) + match.group(2)
                
                tracker.add_change(
                    change_type="MARKDOWN_HEADING_REPAIR",
                    before=original.strip(),
                    after=repaired.strip(),
                    rule="REMOVE_BOLD_FROM_HEADING",
                    confidence=1.0
                )
                normalized_lines.append(repaired)
            else:
                normalized_lines.append(line)
                
        return '\n'.join(normalized_lines)
