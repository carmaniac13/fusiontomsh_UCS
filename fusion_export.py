import adsk.core


def is_visible_body(body):
    try:
        return body.isVisible
    except Exception:
        try:
            return body.isLightBulbOn
        except Exception:
            return False


def is_solid_body(body):
    try:
        return bool(body.isSolid)
    except Exception:
        return False


def collect_visible_bodies(design):
    root_comp = design.rootComponent
    visible_bodies = []

    for body in root_comp.bRepBodies:
        if is_visible_body(body):
            visible_bodies.append((body, body.name or "Body"))

    for occurrence in root_comp.allOccurrences:
        occurrence_name = occurrence.fullPathName if occurrence.fullPathName else occurrence.name
        for body in occurrence.bRepBodies:
            if is_visible_body(body):
                body_name = body.name if body.name else "Body"
                visible_bodies.append((body, f"{occurrence_name}:{body_name}"))

    return visible_bodies


def unique_group_name(base_name, existing_names):
    if base_name not in existing_names:
        existing_names.add(base_name)
        return base_name

    suffix = 2
    while f"{base_name}_{suffix}" in existing_names:
        suffix += 1

    unique_name = f"{base_name}_{suffix}"
    existing_names.add(unique_name)
    return unique_name


def export_body_to_step(design, export_mgr, body, step_path):
    try:
        step_options = export_mgr.createSTEPExportOptions(step_path, body)
        export_mgr.execute(step_options)
        return
    except Exception:
        pass

    temp_occ = None
    try:
        transform = adsk.core.Matrix3D.create()
        temp_occ = design.rootComponent.occurrences.addNewComponent(transform)
        body.copyToComponent(temp_occ)
        step_options = export_mgr.createSTEPExportOptions(step_path, temp_occ.component)
        export_mgr.execute(step_options)
    finally:
        if temp_occ:
            try:
                temp_occ.deleteMe()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# UCS (User Coordinate System) transform helpers
# ---------------------------------------------------------------------------

def _get_ucs_transform_from_input(ucs_input):
    """Return (origin, x_axis, y_axis, z_axis) for the selected UCS, or world
    defaults if no UCS is selected.
    """
    if ucs_input and ucs_input.selectionCount > 0:
        ucs = adsk.fusion.UserCoordinateSystem.cast(ucs_input.selection(0).entity)
        if ucs:
            matrix = ucs.transform
            return matrix.getAsCoordinateSystem()
    origin = adsk.core.Point3D.create(0, 0, 0)
    x_axis = adsk.core.Vector3D.create(1, 0, 0)
    y_axis = adsk.core.Vector3D.create(0, 1, 0)
    z_axis = adsk.core.Vector3D.create(0, 0, 1)
    return origin, x_axis, y_axis, z_axis


def _ucs_to_inverse_affine_array(origin, x_axis, y_axis, z_axis):
    """Build a 16-entry flat (row-major 4x4) array that maps world-space points
    into UCS-local space. The UCS transform matrix maps local->world, so we
    invert it: for an orthonormal rotation+translation matrix, the inverse is
    [ R^T | -R^T*t ; 0 0 0 | 1 ].

    Fusion internal units are centimetres; Gmsh mesh nodes are in millimetres
    (see FUSION_TO_GMSH_LENGTH_SCALE). The origin is converted cm->mm so the
    translation component matches the mesh scale. The axis vectors are unit
    directions and need no unit conversion.
    """
    # Convert origin from Fusion cm to Gmsh mm
    ox, oy, oz = origin.x * 10.0, origin.y * 10.0, origin.z * 10.0
    tx = -(x_axis.x * ox + x_axis.y * oy + x_axis.z * oz)
    ty = -(y_axis.x * ox + y_axis.y * oy + y_axis.z * oz)
    tz = -(z_axis.x * ox + z_axis.y * oy + z_axis.z * oz)
    return [
        x_axis.x, x_axis.y, x_axis.z, tx,
        y_axis.x, y_axis.y, y_axis.z, ty,
        z_axis.x, z_axis.y, z_axis.z, tz,
        0.0,      0.0,      0.0,      1.0,
    ]


def _resolve_ucs_from_settings(design, settings):
    """Read ucs_token from settings, resolve the entity, and return
    (origin, x_axis, y_axis, z_axis) or None if no valid UCS is stored."""
    token = settings.get("ucs_token", "") if isinstance(settings, dict) else ""
    if not token or not design:
        return None
    try:
        entities = list(design.findEntityByToken(token) or [])
    except Exception:
        return None
    for ent in entities:
        try:
            if isinstance(ent, adsk.fusion.UserCoordinateSystem):
                matrix = ent.transform
                return matrix.getAsCoordinateSystem()
        except Exception:
            continue
    return None
