"""INA219B input loading for the two independent ngspice fixtures."""


def probes(high, low, active):
    # SBOS448G section 6.5. Active bias is typical. Off uses a 0.5 uA
    # sensitivity on each pin. Taper to zero below 1 V rather than drive
    # a disconnected input negative with an ideal current sink. No ESD
    # clamp, internal sampling capacitor or behavior outside the rails.
    bias = "20u" if active else "0.5u"
    return f"""R53 {high} mp 10
R54 {low} mn 10
Bp mp 0 I={bias}*min(1,max(0,V(mp)))
Bn mn 0 I={bias}*min(1,max(0,V(mn)))
{"Rinmn mn 0 320k" if active else ""}"""
