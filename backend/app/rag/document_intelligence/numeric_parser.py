"""
Numeric and Locale-Aware Parsing Utilities for Agricultural Tables.
Handles Vietnamese/English decimal formats, percentages, ranges, and units
with exact Decimal arithmetic preservation.
"""

from decimal import Decimal, InvalidOperation
import re
from typing import Any, Dict, Optional, Tuple
from .models import DataType


class NumericParser:
    """Robust parser for table cell numbers, units, and ranges."""

    # Matches percentages e.g. "35%", "12.5 %", "12,5%"
    PERCENT_REGEX = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*%\s*$")
    
    # Matches numeric ranges e.g. "15 - 20", "15-20", "15,5 - 20,5"
    RANGE_REGEX = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*(?:-|đến|to|~)\s*([+-]?\d+(?:[.,]\d+)?)\s*(.*)$", re.IGNORECASE)

    # Unit extraction from headers or strings e.g. "Kc (mm/ngày)", "Nhu cầu (tấn/ha)"
    UNIT_REGEX = re.compile(r"[\(\[\{]([^\)\]\}]+)[\)\]\}]")

    # Common missing / placeholder tokens
    MISSING_TOKENS = {"", "-", "--", "---", "n/a", "na", "none", "null", "chưa rõ", "không", "k/c"}

    @classmethod
    def parse_cell(
        cls,
        raw_text: str,
        column_unit: Optional[str] = None
    ) -> Tuple[DataType, Any, Optional[Decimal], Optional[str]]:
        """
        Parses raw text cell content.
        Returns: (data_type, normalized_value, numeric_value, unit)
        """
        if raw_text is None:
            return DataType.STRING, "", None, column_unit

        text = raw_text.strip()
        if not text:
            return DataType.STRING, "", None, column_unit

        # Check for missing tokens
        if text.lower() in cls.MISSING_TOKENS:
            return DataType.STRING, text, None, column_unit

        # 1. Percentage check
        percent_match = cls.PERCENT_REGEX.match(text)
        if percent_match:
            raw_num = percent_match.group(1)
            dec = cls._parse_decimal(raw_num)
            if dec is not None:
                return DataType.PERCENTAGE, f"{dec}%", dec, "%"

        # 2. Range check
        range_match = cls.RANGE_REGEX.match(text)
        if range_match:
            r_start = cls._parse_decimal(range_match.group(1))
            r_end = cls._parse_decimal(range_match.group(2))
            suffix_unit = range_match.group(3).strip() or column_unit
            if r_start is not None and r_end is not None:
                norm = f"{r_start} - {r_end}"
                # For range, numeric_value can represent midpoint for aggregations if needed
                midpoint = (r_start + r_end) / Decimal(2)
                return DataType.RANGE, norm, midpoint, suffix_unit

        # 3. Dedicated number with optional trailing unit e.g. "150 kg", "2.5 mm", "32 °C"
        num_unit_match = re.match(r"^([+-]?\s*[\d.,]+(?:[eE][+-]?\d+)?)\s*([a-zA-Z\u00C0-\u1EF9/°%℃²³]+.*)?$", text)
        if num_unit_match:
            candidate_num = num_unit_match.group(1).replace(" ", "")
            trailing_unit = (num_unit_match.group(2) or "").strip() or column_unit
            dec = cls._parse_decimal(candidate_num)
            if dec is not None:
                return DataType.NUMBER, float(dec), dec, trailing_unit

        # 4. Fallback to string
        return DataType.STRING, text, None, column_unit

    @classmethod
    def _parse_decimal(cls, num_str: str) -> Optional[Decimal]:
        """
        Disambiguates Vietnamese vs English decimal formatting:
        e.g.
        - "1.250,5" -> 1250.5 (Vietnamese thousand dot, decimal comma)
        - "1,250.5" -> 1250.5 (English thousand comma, decimal dot)
        - "0,75"    -> 0.75 (Vietnamese comma decimal)
        - "0.75"    -> 0.75 (Standard dot decimal)
        - "1,250"   -> 1250 or 1.25 depending on digits
        """
        cleaned = num_str.strip().replace(" ", "")
        if not cleaned:
            return None

        # Both dot and comma present
        if "." in cleaned and "," in cleaned:
            last_dot = cleaned.rfind(".")
            last_comma = cleaned.rfind(",")
            if last_comma > last_dot:
                # Format: 1.250,50 -> remove dots, replace comma with dot
                std = cleaned.replace(".", "").replace(",", ".")
            else:
                # Format: 1,250.50 -> remove commas
                std = cleaned.replace(",", "")
            try:
                return Decimal(std)
            except InvalidOperation:
                return None

        # Only comma present
        if "," in cleaned:
            parts = cleaned.split(",")
            # If comma followed by exactly 3 digits and multiple commas: thousand separator e.g. 1,000,000
            if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3 and not parts[0].startswith("0")):
                # Likely thousand separator e.g. 1,250
                try:
                    return Decimal(cleaned.replace(",", ""))
                except InvalidOperation:
                    pass
            # Otherwise decimal comma e.g. 0,75 or 12,5
            try:
                return Decimal(cleaned.replace(",", "."))
            except InvalidOperation:
                return None

        # Only dot present
        if "." in cleaned:
            parts = cleaned.split(".")
            # If multiple dots e.g. 1.000.000 -> Vietnamese thousand separators
            if len(parts) > 2:
                try:
                    return Decimal(cleaned.replace(".", ""))
                except InvalidOperation:
                    return None
            # If single dot followed by 3 digits and not leading 0 e.g. 327.050, 95.000, 30.000, 10.500
            # In Vietnamese agricultural and economic tables, '.' is used as thousand separator for integer quantities
            if len(parts) == 2 and len(parts[1]) == 3 and not parts[0].startswith("0"):
                try:
                    return Decimal(cleaned.replace(".", ""))
                except InvalidOperation:
                    pass
            try:
                return Decimal(cleaned)
            except InvalidOperation:
                return None

        # Pure integer
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None

    KNOWN_NON_UNITS = {
        "tiếp theo", "continued", "cont", "ghi chú", "note", "tt",
        "p2o5", "p₂o₅", "k2o", "k₂o", "n", "cac2", "cac₂",
    }

    VALID_UNIT_INDICATORS = {
        "/", "%", "°", "²", "³", "kg", "tấn", "tạ", "yến", "g", "mg",
        "lít", "lit", "ml", "ha", "sào", "m", "cm", "mm", "cây", "con",
        "quả", "trái", "ngày", "tháng", "năm", "ppm", "đv",
        "đ", "đồng", "vnd", "1.000đ", "1.000 đ", "1000đ", "lần", "t/ha"
    }

    @classmethod
    def extract_unit_from_header(cls, header: str) -> Optional[str]:
        """Extracts unit inside parentheses from column header or caption."""
        match = cls.UNIT_REGEX.search(header)
        if match:
            u = match.group(1).strip()
            u_lower = u.lower()
            if u_lower in cls.KNOWN_NON_UNITS:
                return None
            if "," in u and not any(cur in u_lower for cur in ("đ", "đồng", "vnd", "1.000")):
                return None
            if any(ind in u_lower for ind in cls.VALID_UNIT_INDICATORS):
                return u
        return None
