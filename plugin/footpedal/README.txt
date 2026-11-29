Foot switches are set to use hidden function keys (F13-F24).  This maps those function
keys to named actions for ease of use:
  F13 - ikkegol dual twin foot switch left pedal
  F14 - ikkegol dual twin foot switch right pedal
  F15 - olympus rs31h/31n foot switch left pedal
  F16 - olympus rs31h/31n foot switch center pedal
  F17 - olympus rs31h/31n foot switch right pedal
  F18 - olympus rs31h/31n foot switch top pedal
  F19 - ikkegol single foot switch

There is an included olympus_rs31h.xml containing a template that can be loaded in the
Olympus FTSW tool to set the pedals to the right keys.  The settings can't be done through their
tool GUI.

Footpedal actions do nothing by default and should be overriden in Context.

PedalTracker in pedal_tracker.py can be used to track information about pedals (e.g. held state).
Decorate the contextual override to use:
  pedal_tracker = PedalTracker()
  ...
  @pedal_tracker.track
  def footpedal_id_down()

Footpedal function action names must match the format:
  - footpedal_<id>_down
  - footpedal_<id>_up
