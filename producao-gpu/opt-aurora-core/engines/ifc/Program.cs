using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;
using GeometryGym.Ifc;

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

try
{
    string raw = File.ReadAllText(path);

    var declared = Regex.Matches(
        raw,
        @"(?m)^\s*#(\d+)\s*=\s*(IFC[A-Z0-9_]+)\s*\(",
        RegexOptions.IgnoreCase)
        .Select(m => new
        {
            id = int.Parse(m.Groups[1].Value),
            type = m.Groups[2].Value.ToUpperInvariant()
        }).ToArray();

    if (declared.Length == 0)
        throw new Exception("No supported STEP records detected.");

    if (declared.Select(e => e.id).Distinct().Count()
        != declared.Length)
        throw new Exception("Duplicate IFC identifiers.");

    var db = new DatabaseIfc(path);

    var records = declared.Select(d =>
    {
        var entity = db[d.id];

        string? actualType = entity?.GetType().Name;

        return new
        {
            id = d.id,
            declared_type = d.type,
            parsed_type = actualType,
            found = entity != null,
            type_matches = actualType != null &&
                actualType.Equals(
                    d.type,
                    StringComparison.OrdinalIgnoreCase),
            public_properties = entity?.GetType()
                .GetProperties()
                .Select(p => p.Name)
                .Distinct()
                .OrderBy(n => n)
                .ToArray()
        };
    }).ToArray();

    object? ReadProperty(object? entity, string property)
{
    return entity?.GetType().GetProperty(property)?.GetValue(entity);
}

object? Describe(object? entity)
{
    if (entity == null)
        return null;

    return new
    {
        type = entity.GetType().Name,
        name = ReadProperty(entity, "Name")?.ToString(),
        global_id = ReadProperty(entity, "GlobalId")?.ToString(),
        step_id = ReadProperty(entity, "StepId")?.ToString()
    };
}

object?[] DescribeCollection(object? collection)
{
    if (collection is System.Collections.IEnumerable values)
        return values.Cast<object>().Select(item =>
{
    var t = item.GetType();

    if (t.IsGenericType &&
        t.GetGenericTypeDefinition() ==
        typeof(System.Collections.Generic.KeyValuePair<,>))
    {
        return Describe(ReadProperty(item, "Value"));
    }

    return Describe(item);
}).ToArray();

    return Array.Empty<object?>();
}

var relationships = declared
    .Where(d => d.type.StartsWith("IFCREL"))
    .Select(d =>
    {
        var entity = db[d.id];

        var fields = d.type switch
        {
            "IFCRELAGGREGATES" =>
                ("RelatingObject", "RelatedObjects"),
            "IFCRELCONTAINEDINSPATIALSTRUCTURE" =>
                ("RelatingStructure", "RelatedElements"),
            "IFCRELASSOCIATESMATERIAL" =>
                ("RelatingMaterial", "RelatedObjects"),
            "IFCRELDEFINESBYPROPERTIES" =>
                ("RelatingPropertyDefinition", "RelatedObjects"),
            _ => ("", "")
        };

        var parent = fields.Item1 == ""
            ? null
            : Describe(ReadProperty(entity, fields.Item1));

        var children = fields.Item2 == ""
            ? Array.Empty<object?>()
            : DescribeCollection(ReadProperty(entity, fields.Item2));

        return new
        {
            id = d.id,
            type = d.type,
            relating = parent,
            related = children,
            state = parent != null && children.Length > 0 && d.type != "IFCRELDEFINESBYPROPERTIES"
                ? "RELATIONSHIP_EXTRACTED"
                : "REVIEW_REQUIRED"
        };
    }).ToArray();

var materials = declared
    .Where(d => d.type == "IFCMATERIAL")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            name = ReadProperty(entity, "Name")?.ToString(),
            category = ReadProperty(entity, "Category")?.ToString(),
            description = ReadProperty(entity, "Description")?.ToString(),
            technical_properties_verified = false
        };
    }).ToArray();

var propertySets = declared
    .Where(d => d.type == "IFCPROPERTYSET")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            name = ReadProperty(entity, "Name")?.ToString(),
            properties = DescribeCollection(
                ReadProperty(entity, "HasProperties"))
        };
    }).ToArray();

var singleValues = declared
    .Where(d => d.type == "IFCPROPERTYSINGLEVALUE")
    .Select(d =>
    {
        var entity = db[d.id];
        var nominal = ReadProperty(entity, "NominalValue");

        return new
        {
            id = d.id,
            name = ReadProperty(entity, "Name")?.ToString(),
            nominal_type = nominal?.GetType().Name,
            nominal_text = nominal?.ToString(),
            underlying_value =
                Convert.ToString(
    ReadProperty(nominal, "Value"),
    System.Globalization.CultureInfo.InvariantCulture),
numeric_value = ReadProperty(nominal, "Value"),
            explicit_unit =
                Describe(ReadProperty(entity, "Unit")),
            unit_verified = false
        };
    }).ToArray();

var propertyLinks = declared
    .Where(d => d.type == "IFCRELDEFINESBYPROPERTIES")
    .Select(d =>
    {
        var entity = db[d.id];

        var definition = ReadProperty(
            entity, "RelatingPropertyDefinition");

        var definitions =
            definition is System.Collections.IEnumerable collection
            && definition is not string
                ? collection.Cast<object>().Select(Describe).ToArray()
                : new[] { Describe(definition) };

        return new
        {
            id = d.id,
            property_definitions = definitions,
            related_objects = DescribeCollection(
                ReadProperty(entity, "RelatedObjects")),
            validation_complete = false
        };
    }).ToArray();

var units = declared
    .Where(d => d.type == "IFCSIUNIT")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            unit_type = ReadProperty(entity, "UnitType")?.ToString(),
            name = ReadProperty(entity, "Name")?.ToString(),
            prefix = ReadProperty(entity, "Prefix")?.ToString()
        };
    }).ToArray();

var projectUnitAssignment =
    ReadProperty(db.Project, "UnitsInContext");

var assignedUnits = DescribeCollection(
    ReadProperty(projectUnitAssignment, "Units"));

var lengthUnits = units.Where(u =>
    string.Equals(u.unit_type, "LENGTHUNIT",
        StringComparison.OrdinalIgnoreCase) &&
    string.Equals(u.name, "METRE",
        StringComparison.OrdinalIgnoreCase) &&
    assignedUnits.Any(a =>
        ReadProperty(a, "step_id")?.ToString() ==
        u.id.ToString())
).ToArray();

double? PrefixFactor(string? prefix)
{
    return prefix?.ToUpperInvariant() switch
    {
        null or "" or "NONE" => 1.0,
        "MILLI" => 0.001,
        "CENTI" => 0.01,
        "DECI" => 0.1,
        "KILO" => 1000.0,
        "MICRO" => 0.000001,
        _ => null
    };
}

double? lengthFactor = lengthUnits.Length == 1
    ? PrefixFactor(lengthUnits[0].prefix)
    : null;

bool scaleAgreement =
    lengthFactor.HasValue &&
    double.IsFinite(db.ScaleSI) &&
    Math.Abs(lengthFactor.Value - db.ScaleSI) < 1e-12;

var normalizedLengths = declared
    .Where(d => d.type == "IFCPROPERTYSINGLEVALUE")
    .Select(d =>
    {
        var entity = db[d.id];
        var nominal = ReadProperty(entity, "NominalValue");
        var rawValue = ReadProperty(nominal, "Value");

        double? value = rawValue switch
        {
            double x when double.IsFinite(x) => x,
            decimal x => (double)x,
            _ => null
        };

        bool supported =
            nominal?.GetType().Name == "IfcLengthMeasure" &&
            ReadProperty(entity, "Unit") == null &&
            value.HasValue &&
            scaleAgreement;

        double? metres = supported
            ? value!.Value * lengthFactor!.Value
            : null;

        bool valid = metres.HasValue &&
            double.IsFinite(metres.Value) &&
            double.IsFinite(metres.Value * 1000);

        return new
        {
            id = d.id,
            name = ReadProperty(entity, "Name")?.ToString(),
            original_value = value,
            value_metres = valid ? metres : null,
            value_millimetres =
                valid ? metres * 1000 : null,
            state = valid
                ? "LENGTH_NORMALIZED"
                : "UNIT_REVIEW_REQUIRED",
            engineering_verified = false
        };
    }).ToArray();

double? GeometryNumber(object? entity, string field)
{
    var value = ReadProperty(entity, field);

    return value switch
    {
        double x when double.IsFinite(x) => x,
        decimal x => (double)x,
        int x => x,
        _ => null
    };
}

var profiles = declared
    .Where(d => d.type == "IFCRECTANGLEPROFILEDEF")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            profile_name =
                ReadProperty(entity, "ProfileName")?.ToString(),
            x_dimension = GeometryNumber(entity, "XDim"),
            y_dimension = GeometryNumber(entity, "YDim"),
            position = Describe(
                ReadProperty(entity, "Position")),
            geometry_verified = false
        };
    }).ToArray();

var extrusions = declared
    .Where(d => d.type == "IFCEXTRUDEDAREASOLID")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            depth = GeometryNumber(entity, "Depth"),
            swept_area = Describe(
                ReadProperty(entity, "SweptArea")),
            direction = Describe(
                ReadProperty(entity, "ExtrudedDirection")),
            position = Describe(
                ReadProperty(entity, "Position")),
            geometry_verified = false
        };
    }).ToArray();

var directions = declared
    .Where(d => d.type == "IFCDIRECTION")
    .Select(d =>
    {
        var entity = db[d.id];

        var ratios = ReadProperty(entity, "DirectionRatios");

        return new
        {
            id = d.id,
            ratios = ratios is System.Collections.IEnumerable seq
                ? seq.Cast<object>().Select(v =>
                    Convert.ToString(v,
                    System.Globalization.CultureInfo.InvariantCulture))
                    .ToArray()
                : Array.Empty<string?>(),
            x = GeometryNumber(entity, "X"),
            y = GeometryNumber(entity, "Y"),
            z = GeometryNumber(entity, "Z")
        };
    }).ToArray();

var shapeRepresentations = declared
    .Where(d => d.type == "IFCSHAPEREPRESENTATION")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            identifier =
                ReadProperty(entity, "RepresentationIdentifier")?.ToString(),
            representation_type =
                ReadProperty(entity, "RepresentationType")?.ToString(),
            items = DescribeCollection(
                ReadProperty(entity, "Items"))
        };
    }).ToArray();

var productsWithGeometry = declared
    .Where(d => d.type == "IFCWALL" || d.type == "IFCOPENINGELEMENT")
    .Select(d =>
    {
        var entity = db[d.id];

        var representation =
            ReadProperty(entity, "Representation");

        return new
        {
            id = d.id,
            name = ReadProperty(entity, "Name")?.ToString(),
            placement = Describe(
                ReadProperty(entity, "ObjectPlacement")),
            representation = Describe(representation),
            shapes = DescribeCollection(
                ReadProperty(representation, "Representations"))
        };
    }).ToArray();

var voidRelationships = declared
    .Where(d => d.type == "IFCRELVOIDSELEMENT")
    .Select(d =>
    {
        var entity = db[d.id];

        var host = ReadProperty(
            entity, "RelatingBuildingElement");

        var opening = ReadProperty(
            entity, "RelatedOpeningElement");

        return new
        {
            id = d.id,
            host = Describe(host),
            opening = Describe(opening),
            state = host != null && opening != null
                ? "VOID_RELATION_EXTRACTED"
                : "REVIEW_REQUIRED",
            intersection_verified = false,
            subtraction_authorized = false
        };
    }).ToArray();

var placements = declared
    .Where(d => d.type == "IFCLOCALPLACEMENT")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            parent = Describe(
                ReadProperty(entity, "PlacementRelTo")),
            relative_placement = Describe(
                ReadProperty(entity, "RelativePlacement")),
            transform_verified = false
        };
    }).ToArray();

var cartesianPoints = declared
    .Where(d => d.type == "IFCCARTESIANPOINT")
    .Select(d =>
    {
        var entity = db[d.id];
        var coordinates = ReadProperty(entity, "Coordinates");

        return new
        {
            id = d.id,
            coordinates =
                coordinates is System.Collections.IEnumerable seq
                ? seq.Cast<object>().Select(v =>
                    Convert.ToString(
                        v,
                        System.Globalization.CultureInfo.InvariantCulture))
                    .ToArray()
                : Array.Empty<string?>(),
            x = GeometryNumber(entity, "X"),
            y = GeometryNumber(entity, "Y"),
            z = GeometryNumber(entity, "Z")
        };
    }).ToArray();

var axisPlacements = declared
    .Where(d => d.type == "IFCAXIS2PLACEMENT3D")
    .Select(d =>
    {
        var entity = db[d.id];

        return new
        {
            id = d.id,
            location = Describe(
                ReadProperty(entity, "Location")),
            axis = Describe(
                ReadProperty(entity, "Axis")),
            reference_direction = Describe(
                ReadProperty(entity, "RefDirection")),
            transform_verified = false
        };
    }).ToArray();

int found = records.Count(e => e.found);
    int matched = records.Count(e => e.type_matches);

    bool unchanged = originalHash == Hash();

    var result = new
    {
        version = "0.9.0-rc4.7.6.3-spatial-lab",
        state = unchanged && matched == declared.Length
            ? "DECLARED_RECORDS_MATCHED"
            : "REVIEW_REQUIRED",
        source_sha256 = originalHash,
        source_unchanged = unchanged,
        ifc_release = db.Release.ToString(),
        scale_si = db.ScaleSI,
        project_found = db.Project != null,
        last_key = db.LastKey(),
        declared_records = declared.Length,
        parsed_records = found,
        matched_types = matched,
        missing_records = declared.Length - found,
        type_mismatches = found - matched,
        entities = records,
cartesian_points = cartesianPoints,
axis_placements_3d = axisPlacements,
spatial_transforms_verified = false,
spatial_intersections_verified = false,
void_relationships = voidRelationships,
void_relationship_count = voidRelationships.Length,
local_placements = placements,
opening_geometry_verified = false,
net_volume_verified = false,
rectangle_profiles = profiles,
extruded_solids = extrusions,
direction_vectors = directions,
shape_representations = shapeRepresentations,
products_with_geometry = productsWithGeometry,
geometry_parameters_extracted = true,
geometry_validated = false,
volume_verified = false,
si_units = units,
assigned_units = assignedUnits,
length_factor_to_si = lengthFactor,
scale_agreement = scaleAgreement,
normalized_lengths = normalizedLengths,
unit_validation_complete = false,
materials = materials,
material_count = materials.Length,
property_sets = propertySets,
property_set_count = propertySets.Length,
single_values = singleValues,
single_value_count = singleValues.Length,
property_links = propertyLinks,
property_link_count = propertyLinks.Length,
properties_verified = false,
relationships = relationships,
relationship_count = relationships.Length,
relationships_extracted = relationships.Count(
    r => r.state == "RELATIONSHIP_EXTRACTED"),
relationship_validation_complete = false,
        entity_inventory_complete = false,
        geometry_complete = false,
        semantic_complete = false,
        measurement_authorized = false,
        production_ready = false
    };

    Console.WriteLine(JsonSerializer.Serialize(
        result,
        new JsonSerializerOptions
        {
            WriteIndented = true
        }));

    return unchanged && matched == declared.Length ? 0 : 1;
}
catch (Exception ex)
{
    Console.Error.WriteLine(ex.ToString());
    return 1;
}








