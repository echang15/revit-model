// Purpose: Read-only probe for the 2026-12-16 markup specs: active design option, L1 walls, floor/ceiling/roof/door/window types, Primary Bedroom roof clearance (dry run)
public static class Script {
  static string Mm(double v) { return System.Math.Round(v * 304.8).ToString(); }
  static string Opt(Autodesk.Revit.DB.Element e) { return e.DesignOption == null ? "Main" : e.DesignOption.Name; }
  public static object Execute(ScriptContext ctx) {
    var doc = ctx.Document;
    var sb = new System.Text.StringBuilder();
    var active = Autodesk.Revit.DB.DesignOption.GetActiveDesignOptionId(doc);
    sb.AppendLine("ACTIVE_OPTION " + (active == Autodesk.Revit.DB.ElementId.InvalidElementId ? "Main Model" : doc.GetElement(active).Name + " " + active.Value));
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.DesignOption))) {
      var o = (Autodesk.Revit.DB.DesignOption)e;
      sb.AppendLine("OPTION " + o.Id.Value + " " + o.Name + (o.IsPrimary ? " (primary)" : ""));
    }
    Autodesk.Revit.DB.View view = null;
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.ViewPlan))) {
      var v = (Autodesk.Revit.DB.ViewPlan)e;
      if (!v.IsTemplate && v.Name == "Level 01  (The Dover)") view = v;
    }
    sb.AppendLine("VIEW " + view.Id.Value);
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc, view.Id).OfClass(typeof(Autodesk.Revit.DB.Wall))) {
      var w = (Autodesk.Revit.DB.Wall)e;
      var lc = w.Location as Autodesk.Revit.DB.LocationCurve; if (lc == null) continue;
      var c = lc.Curve; var a = c.GetEndPoint(0); var b = c.GetEndPoint(1);
      var mk = w.WallType.get_Parameter(Autodesk.Revit.DB.BuiltInParameter.WINDOW_TYPE_ID);
      var hp = w.get_Parameter(Autodesk.Revit.DB.BuiltInParameter.WALL_USER_HEIGHT_PARAM);
      sb.AppendLine("WALL " + w.Id.Value + " | " + w.WallType.Name + " | w" + Mm(w.Width) + " | " + Opt(w) + " | (" + Mm(a.X) + "," + Mm(a.Y) + ")->(" + Mm(b.X) + "," + Mm(b.Y) + ")" + (c is Autodesk.Revit.DB.Line ? "" : " ARC") + " | h" + (hp == null ? "?" : Mm(hp.AsDouble())) + " | mark " + (mk == null ? "" : mk.AsString()));
    }
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.FloorType))) {
      var t = (Autodesk.Revit.DB.FloorType)e; var cs = t.GetCompoundStructure();
      sb.AppendLine("FLOORTYPE " + t.Id.Value + " | " + t.Name + " | w" + (cs == null ? "0" : Mm(cs.GetWidth())));
    }
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.CeilingType)))
      sb.AppendLine("CEILINGTYPE " + e.Id.Value + " | " + e.Name);
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.RoofType)))
      sb.AppendLine("ROOFTYPE " + e.Id.Value + " | " + e.Name);
    var cats = new long[] { (long)Autodesk.Revit.DB.BuiltInCategory.OST_Doors, (long)Autodesk.Revit.DB.BuiltInCategory.OST_Windows,
                            (long)Autodesk.Revit.DB.BuiltInCategory.OST_WallTags, (long)Autodesk.Revit.DB.BuiltInCategory.OST_PlumbingFixtures };
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.FamilySymbol))) {
      var s = (Autodesk.Revit.DB.FamilySymbol)e;
      if (s.Category == null || System.Array.IndexOf(cats, s.Category.Id.Value) < 0) continue;
      var mk = s.get_Parameter(Autodesk.Revit.DB.BuiltInParameter.WINDOW_TYPE_ID);
      sb.AppendLine("SYMBOL " + s.Category.Name + " | " + s.Id.Value + " | " + s.FamilyName + ": " + s.Name + " | mark " + (mk == null ? "" : mk.AsString()));
    }
    foreach (Autodesk.Revit.DB.Element c in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfCategory(Autodesk.Revit.DB.BuiltInCategory.OST_Ceilings).WhereElementIsNotElementType()) {
      var bb = c.get_BoundingBox(null); if (bb == null) continue;
      sb.AppendLine("CEILING " + c.Id.Value + " | " + c.Name + " | (" + Mm(bb.Min.X) + "," + Mm(bb.Min.Y) + ")-(" + Mm(bb.Max.X) + "," + Mm(bb.Max.Y) + ") z" + Mm(bb.Min.Z) + " | " + Opt(c));
    }
    foreach (Autodesk.Revit.DB.Element r in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfCategory(Autodesk.Revit.DB.BuiltInCategory.OST_Roofs).WhereElementIsNotElementType()) {
      var bb = r.get_BoundingBox(null); if (bb == null) continue;
      sb.AppendLine("ROOF " + r.Id.Value + " | " + r.Name + " | (" + Mm(bb.Min.X) + "," + Mm(bb.Min.Y) + "," + Mm(bb.Min.Z) + ")-(" + Mm(bb.Max.X) + "," + Mm(bb.Max.Y) + "," + Mm(bb.Max.Z) + ") | " + Opt(r));
    }
    Autodesk.Revit.DB.View3D v3 = null;
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.View3D))) {
      var v = (Autodesk.Revit.DB.View3D)e; if (!v.IsTemplate && !v.IsPerspective) { v3 = v; break; }
    }
    if (v3 != null) {
      sb.AppendLine("RAYVIEW " + v3.Name);
      var ri = new Autodesk.Revit.DB.ReferenceIntersector(new Autodesk.Revit.DB.ElementCategoryFilter(Autodesk.Revit.DB.BuiltInCategory.OST_Roofs), Autodesk.Revit.DB.FindReferenceTarget.Face, v3);
      ri.FindReferencesInRevitLinks = false;
      foreach (var xmm in new double[] { -900, 0, 1000, 2000, 3000, 3700 })
        foreach (var ymm in new double[] { 9900, 11000, 12192, 13400, 14500 }) {
          var hit = ri.FindNearest(new Autodesk.Revit.DB.XYZ(xmm / 304.8, ymm / 304.8, 0.5), Autodesk.Revit.DB.XYZ.BasisZ);
          sb.AppendLine("ROOFHIT x" + xmm + " y" + ymm + " z" + (hit == null ? "none" : Mm(hit.GetReference().GlobalPoint.Z) + " el " + hit.GetReference().ElementId.Value + " " + Opt(doc.GetElement(hit.GetReference().ElementId))));
        }
    }
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.ElevationMarker))) {
      var m = (Autodesk.Revit.DB.ElevationMarker)e;
      var bb = m.get_BoundingBox(view); if (bb == null) continue;
      var used = "";
      for (int i = 0; i < m.MaximumViewCount; i++) used += (m.IsAvailableIndex(i) ? "-" : m.GetViewId(i).Value.ToString()) + ",";
      sb.AppendLine("ELEVMARKER " + m.Id.Value + " | (" + Mm((bb.Min.X + bb.Max.X) / 2) + "," + Mm((bb.Min.Y + bb.Max.Y) / 2) + ") | views " + used);
    }
    return sb.ToString();
  }
}
