// Purpose: Read-only probe 2 for the 2026-12-16 markup specs: type parameters (doors 101, windows W01/W04/W17), Dover roof underside over the Primary Bedroom, room extents, elevation views, glass materials, door hosts (dry run)
public static class Script {
  static string Mm(double v) { return System.Math.Round(v * 304.8).ToString(); }
  static string Opt(Autodesk.Revit.DB.Element e) { return e.DesignOption == null ? "Main" : e.DesignOption.Name; }
  static string Params(Autodesk.Revit.DB.Element e) {
    var sb = new System.Text.StringBuilder();
    foreach (Autodesk.Revit.DB.Parameter p in e.Parameters) {
      if (p.StorageType == Autodesk.Revit.DB.StorageType.None) continue;
      string v = p.StorageType == Autodesk.Revit.DB.StorageType.Double ? (p.Definition.GetDataType() == Autodesk.Revit.DB.SpecTypeId.Length ? Mm(p.AsDouble()) + "mm" : p.AsValueString())
               : p.StorageType == Autodesk.Revit.DB.StorageType.ElementId ? (p.AsElementId().Value + (p.AsElementId().Value > 0 && doc0.GetElement(p.AsElementId()) != null ? "=" + doc0.GetElement(p.AsElementId()).Name : ""))
               : p.StorageType == Autodesk.Revit.DB.StorageType.Integer ? p.AsInteger().ToString() : p.AsString();
      sb.Append(p.Definition.Name + (p.IsReadOnly ? "(ro)" : "") + "=" + v + "; ");
    }
    return sb.ToString();
  }
  static Autodesk.Revit.DB.Document doc0;
  public static object Execute(ScriptContext ctx) {
    var doc = ctx.Document; doc0 = doc;
    var sb = new System.Text.StringBuilder();
    // Instances and their types
    foreach (long id in new long[] { 2033727, 2033725, 2033726, 2033806, 2033728, 2033823, 2033819, 2033765, 2033762, 2033783, 1706265, 1706352, 1708349, 1708420, 1933475, 1714575, 1706416 }) {
      var e = doc.GetElement(new Autodesk.Revit.DB.ElementId(id));
      if (e == null) { sb.AppendLine("MISSING " + id); continue; }
      var fi = e as Autodesk.Revit.DB.FamilyInstance;
      string host = fi != null && fi.Host != null ? fi.Host.Id.Value.ToString() : "-";
      string loc = "";
      var lp = e.Location as Autodesk.Revit.DB.LocationPoint;
      if (lp != null) loc = "(" + Mm(lp.Point.X) + "," + Mm(lp.Point.Y) + "," + Mm(lp.Point.Z) + ")";
      string facing = fi != null ? " facing(" + System.Math.Round(fi.FacingOrientation.X, 2) + "," + System.Math.Round(fi.FacingOrientation.Y, 2) + ") hand(" + System.Math.Round(fi.HandOrientation.X, 2) + "," + System.Math.Round(fi.HandOrientation.Y, 2) + ")" : "";
      sb.AppendLine("INST " + id + " | " + e.Name + " | " + Opt(e) + " | host " + host + " | " + loc + facing);
      sb.AppendLine("  IP " + Params(e));
    }
    foreach (long id in new long[] { 2131844, 2056503, 1915658, 1914749, 2125275 }) {
      var t = doc.GetElement(new Autodesk.Revit.DB.ElementId(id));
      sb.AppendLine("TYPE " + id + " | " + t.Name);
      sb.AppendLine("  TP " + Params(t));
    }
    // Rooms
    foreach (Autodesk.Revit.DB.Element r in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfCategory(Autodesk.Revit.DB.BuiltInCategory.OST_Rooms)) {
      var bb = r.get_BoundingBox(null); if (bb == null) continue;
      var lp = r.Location as Autodesk.Revit.DB.LocationPoint;
      sb.AppendLine("ROOM " + r.Id.Value + " | " + r.Name + " | " + Opt(r) + " | (" + Mm(bb.Min.X) + "," + Mm(bb.Min.Y) + ")-(" + Mm(bb.Max.X) + "," + Mm(bb.Max.Y) + ") | pt " + (lp == null ? "-" : "(" + Mm(lp.Point.X) + "," + Mm(lp.Point.Y) + ")"));
    }
    // Dover and Charmant roof undersides over the Primary Bedroom via face intersection
    foreach (long rid in new long[] { 2033852, 2014797, 1992101 }) {
      var roof = doc.GetElement(new Autodesk.Revit.DB.ElementId(rid));
      var opt = new Autodesk.Revit.DB.Options(); opt.ComputeReferences = false;
      var faces = new System.Collections.Generic.List<Autodesk.Revit.DB.Face>();
      foreach (Autodesk.Revit.DB.GeometryObject go in roof.get_Geometry(opt)) {
        var so = go as Autodesk.Revit.DB.Solid;
        if (so != null) foreach (Autodesk.Revit.DB.Face f in so.Faces) faces.Add(f);
        var gi = go as Autodesk.Revit.DB.GeometryInstance;
        if (gi != null) foreach (Autodesk.Revit.DB.GeometryObject g2 in gi.GetInstanceGeometry()) { var s2 = g2 as Autodesk.Revit.DB.Solid; if (s2 != null) foreach (Autodesk.Revit.DB.Face f in s2.Faces) faces.Add(f); }
      }
      foreach (var xmm in new double[] { -900, 1400, 3700 })
        foreach (var ymm in new double[] { 9753, 10900, 12192, 13400, 14630 }) {
          var line = Autodesk.Revit.DB.Line.CreateBound(new Autodesk.Revit.DB.XYZ(xmm / 304.8, ymm / 304.8, 0), new Autodesk.Revit.DB.XYZ(xmm / 304.8, ymm / 304.8, 30));
          double lo = 1e9, hi = -1e9;
          foreach (var f in faces) {
            Autodesk.Revit.DB.IntersectionResultArray ira;
            if (f.Intersect(line, out ira) == Autodesk.Revit.DB.SetComparisonResult.Overlap && ira != null)
              foreach (Autodesk.Revit.DB.IntersectionResult ir in ira) { lo = System.Math.Min(lo, ir.XYZPoint.Z); hi = System.Math.Max(hi, ir.XYZPoint.Z); }
          }
          sb.AppendLine("ROOFZ " + rid + " " + Opt(roof) + " x" + xmm + " y" + ymm + " under " + (lo > 1e8 ? "none" : Mm(lo)) + " top " + (hi < -1e8 ? "none" : Mm(hi)));
        }
    }
    // Elevation views
    foreach (long vid in new long[] { 1934772, 1974639, 2169014, 2899949, 2899926, 2900593, 2901425, 2901404, 2910232, 1884780 }) {
      var v = doc.GetElement(new Autodesk.Revit.DB.ElementId(vid)) as Autodesk.Revit.DB.View;
      if (v == null) { sb.AppendLine("VIEWMISSING " + vid); continue; }
      sb.AppendLine("ELEVVIEW " + vid + " | " + v.Name + " | dir(" + System.Math.Round(v.ViewDirection.X, 2) + "," + System.Math.Round(v.ViewDirection.Y, 2) + ") | family type " + doc.GetElement(v.GetTypeId()).Name);
    }
    foreach (Autodesk.Revit.DB.Element e in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.ViewFamilyType))) {
      var t = (Autodesk.Revit.DB.ViewFamilyType)e;
      if (t.ViewFamily == Autodesk.Revit.DB.ViewFamily.Elevation) sb.AppendLine("ELEVTYPE " + t.Id.Value + " | " + t.Name);
    }
    // Glass-like materials
    foreach (Autodesk.Revit.DB.Element m in new Autodesk.Revit.DB.FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.Material))) {
      string n = m.Name.ToLower();
      if (n.Contains("glass") || n.Contains("frost") || n.Contains("obscure") || n.Contains("glaz") || n.Contains("translucent")) sb.AppendLine("MATERIAL " + m.Id.Value + " | " + m.Name);
    }
    // Casework in closets, walls hosting the shelving
    foreach (long id in new long[] { 1726743, 1727107, 1933242, 1975233, 1972465, 1722196, 1722343, 1796550, 1908690, 1908875 }) {
      var e = doc.GetElement(new Autodesk.Revit.DB.ElementId(id));
      var fi = e as Autodesk.Revit.DB.FamilyInstance;
      var lp = e.Location as Autodesk.Revit.DB.LocationPoint;
      sb.AppendLine("FIX " + id + " | " + e.Name + " | " + Opt(e) + " | host " + (fi != null && fi.Host != null ? fi.Host.Id.Value.ToString() : "-") + " | pt " + (lp == null ? "-" : "(" + Mm(lp.Point.X) + "," + Mm(lp.Point.Y) + "," + Mm(lp.Point.Z) + ") rot " + System.Math.Round(lp.Rotation * 180 / System.Math.PI)) + (fi != null ? " facing(" + System.Math.Round(fi.FacingOrientation.X, 2) + "," + System.Math.Round(fi.FacingOrientation.Y, 2) + ")" : "") + " | group " + e.GroupId.Value);
    }
    // Wall tags already in the Dover L1 view
    int tags = 0;
    foreach (Autodesk.Revit.DB.Element t in new Autodesk.Revit.DB.FilteredElementCollector(doc, new Autodesk.Revit.DB.ElementId(1351477)).OfCategory(Autodesk.Revit.DB.BuiltInCategory.OST_WallTags)) tags++;
    sb.AppendLine("WALLTAGS_IN_VIEW " + tags);
    return sb.ToString();
  }
}
