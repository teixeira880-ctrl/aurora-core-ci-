using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text.Json;
using ACadSharp;
using ACadSharp.IO;
using ACadSharp.Entities;

if (args.Length != 1 || !File.Exists(args[0]))
    return 2;

string path = Path.GetFullPath(args[0]);

if (new FileInfo(path).Length > 32 * 1024 * 1024)
    return 2;

string Hash()
{
    using var stream = File.OpenRead(path);
    return Convert.ToHexString(
        SHA256.HashData(stream)).ToLowerInvariant();
}

string originalHash = Hash();
var notifications = new List<string>();

try
{
    using var reader = new DwgReader(path);

    reader.OnNotification += (sender, notification) =>
        notifications.Add(notification.Message);

    CadDocument doc = reader.Read();

    var records = doc.BlockRecords
        .Select(block => new
        {
            name = block.Name,
            handle = block.Handle.ToString("X"),
            entity_count = block.Entities.Count(),
            entities = block.Entities.Select(e => new
            {
                handle = e.Handle.ToString("X"),
                type = e.GetType().Name,
                layer = e.Layer?.Name,
                invisible = e.IsInvisible
            }).ToArray()
        }).ToArray();

    var modelEntities = doc.Entities.ToArray();

    var layerInventory = doc.Layers.Select(layer => new
    {
        name = layer.Name,
        model_entity_count = modelEntities
            .Count(e => e.Layer?.Name == layer.Name),
        entity_types = modelEntities
            .Where(e => e.Layer?.Name == layer.Name)
            .GroupBy(e => e.GetType().Name)
            .ToDictionary(g => g.Key, g => g.Count())
    }).ToArray();

    bool unchanged = originalHash == Hash();

    var result = new
    {
        version = "0.9.0-rc4.6.14-hatch-boundaries-lab",
        state = unchanged
            ? "DEEP_INVENTORY_EXTRACTED"
            : "SOURCE_CHANGED_REVIEW_REQUIRED",
        source_sha256 = originalHash,
        source_unchanged = unchanged,
        model_entity_count = modelEntities.Length,
hatch_boundaries = doc.BlockRecords.Select(b => new
{
    block = b.Name,
    block_handle = b.Handle.ToString("X"),
    hatches = b.Entities.OfType<Hatch>().Select(h => new
    {
        handle = h.Handle.ToString("X"),
        layer = h.Layer?.Name,
        pattern = h.Pattern?.Name,
        solid = h.IsSolid,
        elevation = h.Elevation,
        normal = h.Normal,
        boundary_count = h.Paths.Count,
        boundaries = h.Paths.Select((p, index) => new
        {
            boundary_index = index,
            edge_count = p.Edges.Count(),
            edges = p.Edges.Select(e => new
            {
                type = e.GetType().Name,
                state = e is Hatch.BoundaryPath.Polyline
                    ? "RAW_BOUNDARY_EXTRACTED"
                    : "ADDITIONAL_READER_REQUIRED",
                data = e is Hatch.BoundaryPath.Polyline poly
                    ? (object)new
                    {
                        closed = poly.IsClosed,
                        has_bulge = poly.HasBulge,
                        vertices = poly.Vertices.Select(v => new
                        {
                            x = v.X,
                            y = v.Y,
                            bulge = v.Z
                        }).ToArray()
                    }
                    : null
            }).ToArray()
        }).ToArray(),
        topology_verified = false,
        area_verified = false
    }).ToArray()
}).ToArray(),
hatch_geometry_complete = false,
visual_entities = doc.BlockRecords.Select(b => new
{
    block = b.Name,
    block_handle = b.Handle.ToString("X"),
    entities = b.Entities.OfType<CadWipeoutBase>()
        .Select(e => new
        {
            handle = e.Handle.ToString("X"),
            type = e.GetType().Name,
            layer = e.Layer?.Name,
            invisible = e.IsInvisible,
            insertion = e.InsertPoint,
            u_vector = e.UVector,
            v_vector = e.VVector,
            size = e.Size,
            clipping_state = e.ClippingState,
            clip_type = e.ClipType.ToString(),
            clip_vertices = e.ClipBoundaryVertices
                .Select(v => new
                {
                    x = v.X,
                    y = v.Y
                }).ToArray(),
            definition_handle =
                e.Definition?.Handle.ToString("X"),
            show_image = e.ShowImage,
            flags = e.Flags.ToString(),
            brightness = e.Brightness,
            contrast = e.Contrast,
            fade = e.Fade,
            external_content_loaded = false,
            visibility_verified = false,
            geometry_verified = false
        }).ToArray()
}).ToArray(),
visual_geometry_complete = false,
external_references_resolved = false,
extended_geometry = doc.BlockRecords.Select(b => new
{
    block = b.Name,
    block_handle = b.Handle.ToString("X"),
    entities = b.Entities
        .Where(e => e is Arc or Ellipse or Point)
        .Select(e => new
        {
            handle = e.Handle.ToString("X"),
            layer = e.Layer?.Name,
            type = e.GetType().Name,
            data = e switch
            {
                Arc a => (object)new
                {
                    center = a.Center,
                    radius = a.Radius,
                    normal = a.Normal,
                    start_angle = a.StartAngle,
                    end_angle = a.EndAngle
                },
                Ellipse el => new
                {
                    center = el.Center,
                    major_axis_endpoint = el.MajorAxisEndPoint,
                    radius_ratio = el.RadiusRatio,
                    normal = el.Normal,
                    start_parameter = el.StartParameter,
                    end_parameter = el.EndParameter,
                    full_ellipse = el.IsFullEllipse
                },
                Point p => new
                {
                    location = p.Location
                },
                _ => null
            }
        }).ToArray()
}).ToArray(),
extended_geometry_validated = false,
spatial_blocks = doc.BlockRecords.Select(b => new
{
    block = b.Name,
    handle = b.Handle.ToString("X"),
    base_point = b.BlockEntity?.BasePoint,
    entity_count = b.Entities.Count(),
    geometry_count = b.Entities.Count(
        e => e is Line or Circle or LwPolyline),
    geometry_pending = b.Entities.Count(
        e => e is not (Line or Circle or LwPolyline)),
    geometry = b.Entities.Select(e => new
    {
        handle = e.Handle.ToString("X"),
        layer = e.Layer?.Name,
        type = e.GetType().Name,
        invisible = e.IsInvisible,
        data = e switch
        {
            Line l => (object)new
            {
                start = l.StartPoint,
                end = l.EndPoint
            },
            Circle c => new
            {
                center = c.Center,
                radius = c.Radius,
                normal = c.Normal
            },
            LwPolyline p => new
            {
                closed = p.IsClosed,
                elevation = p.Elevation,
                normal = p.Normal,
                vertices = p.Vertices.Select(v => new
                {
                    x = v.Location.X,
                    y = v.Location.Y,
                    bulge = v.Bulge
                }).ToArray()
            },
            _ => null
        }
    }).ToArray()
}).ToArray(),
coordinate_units_verified = false,
spatial_transform_verified = false,
model_insert_count = modelEntities.OfType<Insert>().Count(),
model_inserts = modelEntities.OfType<Insert>().Select(i => new
{
    handle = i.Handle.ToString("X"),
    layer = i.Layer?.Name,
    block_name = i.Block?.Name,
    block_handle = i.Block?.Handle.ToString("X"),
    block_entity_count = i.Block?.Entities.Count(),
    insertion = new
    {
        x = i.InsertPoint.X,
        y = i.InsertPoint.Y,
        z = i.InsertPoint.Z
    },
    scale = new
    {
        x = i.XScale,
        y = i.YScale,
        z = i.ZScale
    },
    rotation_radians = i.Rotation,
    rotation_degrees = i.Rotation * 180.0 / Math.PI,
    normal = i.Normal,
    rows = i.RowCount,
    columns = i.ColumnCount,
    row_spacing = i.RowSpacing,
    column_spacing = i.ColumnSpacing,
    has_attributes = i.HasAttributes,
    transform_verified = false,
    geometry_expanded = false
}).ToArray(),
nested_inserts = doc.BlockRecords.Select(b => new
{
    block = b.Name,
    handle = b.Handle.ToString("X"),
    insert_count = b.Entities.OfType<Insert>().Count(),
    inserts = b.Entities.OfType<Insert>().Select(i => new
    {
        handle = i.Handle.ToString("X"),
        layer = i.Layer?.Name,
        referenced_block = i.Block?.Name,
        referenced_handle = i.Block?.Handle.ToString("X"),
        insertion = i.InsertPoint,
        scale = new
        {
            x = i.XScale,
            y = i.YScale,
            z = i.ZScale
        },
        rotation_radians = i.Rotation,
        normal = i.Normal,
        rows = i.RowCount,
        columns = i.ColumnCount,
        row_spacing = i.RowSpacing,
        column_spacing = i.ColumnSpacing,
        has_attributes = i.HasAttributes
    }).ToArray()
}).ToArray(),
block_transforms_applied = false,
model_hatch_count = modelEntities.OfType<Hatch>().Count(),
model_hatches = modelEntities.OfType<Hatch>().Select(h => new
{
    handle = h.Handle.ToString("X"),
    layer = h.Layer?.Name,
    pattern = h.Pattern?.Name,
    solid = h.IsSolid,
    associative = h.IsAssociative,
    elevation = h.Elevation,
    normal = h.Normal,
    boundary_count = h.Paths.Count,
    boundaries = h.Paths.Select(p => new
    {
        edge_count = p.Edges.Count(),
        edge_types = p.Edges
            .GroupBy(e => e.GetType().Name)
            .ToDictionary(g => g.Key, g => g.Count())
    }).ToArray(),
    area_verified = false
}).ToArray(),
block_hatches = doc.BlockRecords.Select(b => new
{
    block = b.Name,
    handle = b.Handle.ToString("X"),
    hatch_count = b.Entities.OfType<Hatch>().Count(),
    hatches = b.Entities.OfType<Hatch>().Select(h => new
    {
        handle = h.Handle.ToString("X"),
        layer = h.Layer?.Name,
        pattern = h.Pattern?.Name,
        boundary_count = h.Paths.Count,
        boundaries = h.Paths.Select(p => new
        {
            edge_count = p.Edges.Count(),
            edge_types = p.Edges
                .GroupBy(e => e.GetType().Name)
                .ToDictionary(g => g.Key, g => g.Count())
        }).ToArray(),
        area_verified = false
    }).ToArray()
}).ToArray(),
model_text_count = modelEntities.OfType<MText>().Count(),
model_texts = modelEntities.OfType<MText>().Select(t => new
{
    handle = t.Handle.ToString("X"),
    layer = t.Layer?.Name,
    raw_text = t.Value,
    position = new
    {
        x = t.InsertPoint.X,
        y = t.InsertPoint.Y,
        z = t.InsertPoint.Z
    }
}).ToArray(),
block_texts = doc.BlockRecords.Select(b => new
{
    block = b.Name,
    handle = b.Handle.ToString("X"),
    text_count = b.Entities.OfType<MText>().Count(),
    texts = b.Entities.OfType<MText>().Select(t => new
    {
        handle = t.Handle.ToString("X"),
        layer = t.Layer?.Name,
        raw_text = t.Value,
        position = new
        {
            x = t.InsertPoint.X,
            y = t.InsertPoint.Y,
            z = t.InsertPoint.Z
        }
    }).ToArray()
}).ToArray(),
model_geometry_extracted = modelEntities.Count(
    e => e is Line or Circle or LwPolyline),
model_geometry_pending = modelEntities.Count(
    e => e is not (Line or Circle or LwPolyline)),
model_geometry = modelEntities.Select(e => new
{
    handle = e.Handle.ToString("X"),
    layer = e.Layer?.Name,
    type = e.GetType().Name,
    geometry = e switch
    {
        Line l => (object)new
        {
            start = l.StartPoint,
            end = l.EndPoint
        },
        Circle c => new
        {
            center = c.Center,
            radius = c.Radius,
            normal = c.Normal
        },
        LwPolyline p => new
        {
            elevation = p.Elevation,
            normal = p.Normal,
            vertices = p.Vertices.Select(v => new
            {
                x = v.Location.X,
                y = v.Location.Y,
                bulge = v.Bulge
            }).ToArray()
        },
        _ => null
    }
}).ToArray(),
        layer_count = layerInventory.Length,
        block_record_count = records.Length,
        block_definition_entity_count =
            records.Sum(b => b.entity_count),
        layers = layerInventory,
        block_records = records,
        notifications = notifications,
        notification_count = notifications.Count,
        semantic_complete = false,
        geometry_complete = false,
        measurement_authorized = false,
        production_ready = false
    };

    Console.WriteLine(JsonSerializer.Serialize(result,
        new JsonSerializerOptions
        {
            WriteIndented = true
        }));

    return unchanged ? 0 : 1;
}
catch (Exception ex)
{
    Console.Error.WriteLine(ex.ToString());
    return 1;
}








