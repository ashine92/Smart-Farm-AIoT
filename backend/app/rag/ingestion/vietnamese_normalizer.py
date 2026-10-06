import unicodedata
import re

class VietnameseTextNormalizer:
    """Normalizes Vietnamese text from extracted documents."""
    
    @staticmethod
    def normalize(text: str) -> str:
        if not text:
            return ""
            
        # 1. Unicode Normalization (NFC)
        # Prevents issues where "đ" is represented as "d" + combining diacritic
        text = unicodedata.normalize("NFC", text)
        
        # 2. Basic Whitespace cleanup
        # Replace non-breaking spaces
        text = text.replace("\xa0", " ")
        text = text.replace("\u200b", "") # zero-width space
        
        # 3. PDF Artifacts (broken hyphenation at line breaks)
        # e.g., "nông-\nnghiệp" -> "nông nghiệp"
        # Only do this if it's followed by a lowercase letter to avoid messing up structural hyphens
        text = re.sub(r'(\w+)-\n(\w+)', r'\1 \2', text)
        
        # 4. Remove excessive empty lines (more than 2 -> exactly 2)
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        # 5. Fix broken line wrapping within a paragraph.
        # If a line ends with a lower case letter and the next line starts with a lower case letter,
        # it's highly likely a broken paragraph.
        # But we must be careful not to break tables or lists.
        # For this specific implementation, we will trust the caller's structure or do a very conservative merge.
        # A conservative merge: 
        # text = re.sub(r'(?<=[a-zđáàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ])\n(?=[a-zđáàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ])', ' ', text)
        
        # We will keep it safe: just trim leading/trailing spaces on each line
        lines = [line.strip() for line in text.split('\n')]
        
        # Rejoin
        text = '\n'.join(lines)
        
        # Trim overall
        return text.strip()
