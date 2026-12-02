// SAEngine contributors. MIT Licence (see revit-addin/LICENSE).
//
// The Revit-exported IFC sample of the verification pack (issue #299). When Revit has started,
// this add-in models a small single-storey building in a new project made WITHOUT a template
// (so no Autodesk template or family content is used), with its own wall and floor types and
// materials:
//   - levels "Ground" (0) and "Roof" (3000 mm);
//   - a 10 000 x 6 000 mm box of 200 mm walls (wall centrelines), 3000 mm high, and a 100 mm
//     partition at x = 6000 mm, giving two rooms ("Office", "Store");
//   - a 900 x 2100 mm door opening and a 1500 x 1200 mm window opening (sill 900 mm);
//   - a 150 mm ground slab and a 200 mm roof slab;
// then exports it to IFC2X3 (Coordination View 2.0) and IFC4 (Reference View) with base
// quantities into the folder named by the SAENGINE_IFC_SAMPLE_OUT environment variable,
// writes "done.txt" (or "error.txt") there; the script then closes that Revit.

using Autodesk.Revit.ApplicationServices;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using Autodesk.Revit.DB.Events;

namespace SAEngine.IfcSample;

public sealed class SampleApp : IExternalDBApplication
{
    public ExternalDBApplicationResult OnStartup(ControlledApplication application)
    {
        application.ApplicationInitialized += OnInitialized;
        return ExternalDBApplicationResult.Succeeded;
    }

    public ExternalDBApplicationResult OnShutdown(ControlledApplication application)
        => ExternalDBApplicationResult.Succeeded;

    private static void OnInitialized(object? sender, ApplicationInitializedEventArgs e)
    {
        var outDir = Environment.GetEnvironmentVariable("SAENGINE_IFC_SAMPLE_OUT");
        if (string.IsNullOrEmpty(outDir) || sender is not Application app)
        {
            return; // not a sample run: Revit starts as usual
        }
        Directory.CreateDirectory(outDir);
        try
        {
            var doc = app.NewProjectDocument(UnitSystem.Metric);
            Build(doc);
            Export(doc, outDir, "saengine-revit-sample-ifc2x3", IFCVersion.IFC2x3CV2);
            Export(doc, outDir, "saengine-revit-sample-ifc4", IFCVersion.IFC4RV);
            File.WriteAllText(Path.Combine(outDir, "done.txt"), $"Revit {app.VersionNumber} {app.VersionBuild}\n");
            doc.Close(false);
        }
        catch (Exception ex)
        {
            File.WriteAllText(Path.Combine(outDir, "error.txt"), ex.ToString());
        }
    }

    private static double Mm(double mm) => UnitUtils.ConvertToInternalUnits(mm, UnitTypeId.Millimeters);

    private static XYZ P(double x, double y, double z = 0) => new(Mm(x), Mm(y), Mm(z));

    private static void Build(Document doc)
    {
        using var t = new Transaction(doc, "SAEngine IFC sample");
        t.Start();

        doc.ProjectInformation.Name = "SAEngine Revit IFC sample";
        doc.ProjectInformation.Number = "SAE-299";
        doc.ProjectInformation.Author = "SAEngine contributors";

        // Levels: reuse the project's first level as Ground, add Roof.
        var levels = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).ToList();
        var ground = levels.FirstOrDefault() ?? Level.Create(doc, 0);
        ground.Elevation = 0;
        ground.Name = "Ground";
        foreach (var extra in levels.Skip(1))
        {
            doc.Delete(extra.Id);
        }
        var roof = Level.Create(doc, Mm(3000));
        roof.Name = "Roof";

        // Materials and types of our own.
        var concrete = MaterialOf(doc, "SAE Concrete", MaterialClass("Concrete"));
        var masonry = MaterialOf(doc, "SAE Brick masonry", MaterialClass("Masonry"));
        var baseWall = new FilteredElementCollector(doc).OfClass(typeof(WallType)).Cast<WallType>()
            .First(w => w.Kind == WallKind.Basic);
        var wall200 = WallTypeOf(doc, baseWall, "SAE Wall 200 brick", 200, masonry);
        var wall100 = WallTypeOf(doc, baseWall, "SAE Partition 100 brick", 100, masonry);
        var baseFloor = new FilteredElementCollector(doc).OfClass(typeof(FloorType)).Cast<FloorType>()
            .First(f => !f.IsFoundationSlab);
        var slab150 = FloorTypeOf(doc, baseFloor, "SAE Slab 150 concrete", 150, concrete);
        var slab200 = FloorTypeOf(doc, baseFloor, "SAE Roof slab 200 concrete", 200, concrete);

        // Walls: centrelines of a 10 x 6 m box and the partition at x = 6 m.
        var corners = new[] { P(0, 0), P(10000, 0), P(10000, 6000), P(0, 6000) };
        var walls = new List<Wall>();
        for (var i = 0; i < 4; i++)
        {
            walls.Add(Wall.Create(doc, Line.CreateBound(corners[i], corners[(i + 1) % 4]), wall200.Id, ground.Id, Mm(3000), 0, false, false));
        }
        var partition = Wall.Create(doc, Line.CreateBound(P(6000, 0), P(6000, 6000)), wall100.Id, ground.Id, Mm(3000), 0, false, false);
        foreach (var w in walls.Append(partition))
        {
            w.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE).Set(roof.Id); // top at Roof
        }

        // Openings: a door in the south wall, a window in the north wall.
        doc.Create.NewOpening(walls[0], P(2000, 0, 0), P(2900, 0, 2100));
        doc.Create.NewOpening(walls[2], P(7500, 6000, 900), P(9000, 6000, 2100));

        // Slabs over the walls' outer faces.
        Floor.Create(doc, [Rectangle(-100, -100, 10100, 6100, 0)], slab150.Id, ground.Id);
        Floor.Create(doc, [Rectangle(-100, -100, 10100, 6100, 3000)], slab200.Id, roof.Id);

        t.Commit();

        // Rooms in the two closed areas of the ground level.
        using var r = new Transaction(doc, "SAEngine IFC sample rooms");
        r.Start();
        var office = doc.Create.NewRoom(ground, new UV(Mm(3000), Mm(3000)));
        office.Name = "Office";
        office.Number = "1";
        office.get_Parameter(BuiltInParameter.ROOM_UPPER_LEVEL).Set(roof.Id);
        var store = doc.Create.NewRoom(ground, new UV(Mm(8000), Mm(3000)));
        store.Name = "Store";
        store.Number = "2";
        store.get_Parameter(BuiltInParameter.ROOM_UPPER_LEVEL).Set(roof.Id);
        r.Commit();
    }

    private static string MaterialClass(string name) => name;

    private static ElementId MaterialOf(Document doc, string name, string materialClass)
    {
        var id = Material.Create(doc, name);
        var material = (Material)doc.GetElement(id);
        material.MaterialClass = materialClass;
        material.MaterialCategory = materialClass;
        return id;
    }

    private static WallType WallTypeOf(Document doc, WallType from, string name, double thickness, ElementId material)
    {
        var type = (WallType)from.Duplicate(name);
        type.SetCompoundStructure(OneLayer(type.GetCompoundStructure(), thickness, material));
        return type;
    }

    private static FloorType FloorTypeOf(Document doc, FloorType from, string name, double thickness, ElementId material)
    {
        var type = (FloorType)from.Duplicate(name);
        type.SetCompoundStructure(OneLayer(type.GetCompoundStructure(), thickness, material));
        return type;
    }

    /// <summary>The type's own structure (its end caps and wrapping kept) with one structural layer.</summary>
    private static CompoundStructure OneLayer(CompoundStructure structure, double thickness, ElementId material)
    {
        structure.SetLayers([new CompoundStructureLayer(Mm(thickness), MaterialFunctionAssignment.Structure, material)]);
        structure.SetNumberOfShellLayers(ShellLayerType.Exterior, 0);
        structure.SetNumberOfShellLayers(ShellLayerType.Interior, 0);
        structure.StructuralMaterialIndex = 0;
        return structure;
    }

    private static CurveLoop Rectangle(double x0, double y0, double x1, double y1, double z)
    {
        var a = P(x0, y0, z);
        var b = P(x1, y0, z);
        var c = P(x1, y1, z);
        var d = P(x0, y1, z);
        return CurveLoop.Create([Line.CreateBound(a, b), Line.CreateBound(b, c), Line.CreateBound(c, d), Line.CreateBound(d, a)]);
    }

    private static void Export(Document doc, string folder, string name, IFCVersion version)
    {
        var options = new IFCExportOptions { FileVersion = version, WallAndColumnSplitting = false, ExportBaseQuantities = true };
        // The IFC exporter reads its settings as named options: base quantities (Qto_*), the
        // IFC common property sets (Pset_*), no Revit-internal property sets, room boundaries.
        options.AddOption("ExportBaseQuantities", "true");
        options.AddOption("ExportIFCCommonPropertySets", "true");
        options.AddOption("ExportInternalRevitPropertySets", "false");
        options.AddOption("SpaceBoundaries", "1");
        // IFC export changes the document while it runs: in a transaction that is then rolled back.
        using var t = new Transaction(doc, "IFC export");
        t.Start();
        if (!doc.Export(folder, name + ".ifc", options))
        {
            throw new InvalidOperationException($"IFC export {version} returned false");
        }
        t.RollBack();
    }
}
