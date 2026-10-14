"""
Irrigation Decision Support Module — FAO-56 based calculations.

This module is a Proof-of-Concept (PoC) implementing:
- FAO-56 Penman–Monteith ET0 calculation
- Crop evapotranspiration (ETc) estimation
- Root-zone soil water balance
- Irrigation trigger logic

STATUS: PoC / NOT VALIDATED for operational use.
All crop-specific parameters for MD2 pineapple are labeled as
ASSUMPTION/DEMONSTRATION unless sourced from peer-reviewed literature.
"""
