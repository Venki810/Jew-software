"""
Invoice maths - ONE place so the browser preview and the server agree.

  metal value = net_wt x rate/gm
  making      = metal value x making%   (or net_wt x making per gm)
  wastage     = net_wt x wastage% x rate/gm
  stone       = stone charge (flat)
  GST 3%  on  metal + wastage + stone      GST 5%  on  making
  discount reduces taxable value proportionally (before GST)
  old-gold exchange is deducted from the payable amount
  total is rounded to the nearest rupee (round-off shown separately)
"""


def r2(x):
    return round(float(x or 0) + 1e-9, 2)


def calc_line(l):
    net = float(l.get("net_wt") or 0)
    rate = float(l.get("rate") or 0)
    mk_val = float(l.get("making_value") or 0)
    mk_type = l.get("making_type") or "%"
    waste_pct = float(l.get("wastage_pct") or 0)
    stone = float(l.get("stone_charge") or 0)
    metal = net * rate
    making = metal * mk_val / 100.0 if mk_type == "%" else net * mk_val
    wastage = net * waste_pct / 100.0 * rate
    taxable = metal + making + wastage + stone
    return {"metal_value": r2(metal), "making_amount": r2(making), "wastage_amount": r2(wastage),
            "stone_charge": r2(stone), "line_total": r2(taxable),
            "metal_base": r2(metal + wastage + stone), "making_base": r2(making)}


def calc_invoice(lines, discount=0.0, old_gold_value=0.0, gst_metal=3.0, gst_making=5.0):
    calcs = [calc_line(l) for l in lines]
    subtotal = sum(c["line_total"] for c in calcs)
    discount = min(max(float(discount or 0), 0.0), subtotal)
    factor = (subtotal - discount) / subtotal if subtotal else 1.0
    gst_m = r2(sum(c["metal_base"] for c in calcs) * factor * gst_metal / 100.0)
    gst_k = r2(sum(c["making_base"] for c in calcs) * factor * gst_making / 100.0)
    taxable = r2(subtotal - discount)
    gross = taxable + gst_m + gst_k - float(old_gold_value or 0)
    total = float(round(gross))
    return {"lines": calcs, "subtotal": r2(subtotal), "discount": r2(discount), "taxable": taxable,
            "gst_metal": gst_m, "gst_making": gst_k, "gst_total": r2(gst_m + gst_k),
            "old_gold_value": r2(old_gold_value), "round_off": r2(total - gross), "total": total}


def metal_rate_for(category, purity, rates):
    """Rate per gm for a category/purity from {'Gold24','Gold22','Silver'(per kg),'Platinum'}."""
    p = (purity or "").upper()
    if category == "Silver":
        return rates.get("Silver", 0) / 1000.0 * (0.925 / 0.999 if p == "925" else 1)
    if category == "Platinum":
        return rates.get("Platinum", 0)
    k = 22
    if p.endswith("K"):
        try:
            k = int(p[:-1])
        except ValueError:
            k = 22
    return rates.get("Gold24", 0) * k / 24.0


def est_cost(c):
    """Estimated cost of goods for one calculated line (item purchase cost is not tracked per piece):
    ~95.5% of metal value + 90% of stone charge + 25% of making. Tweak to match your margins."""
    return round(c["metal_value"] * 0.955 + c["stone_charge"] * 0.9 + c["making_amount"] * 0.25, 2)
