# bl_info is a dictionary that contains metadata about the add-on.
bl_info = {
    "name": "Workflow Tools",
    "author": "Jules",
    "version": (1, 1, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > Workflow",
    "description": "A collection of tools to improve workflow, including an asset fetcher, quick origin tool, modifier manager, and lighting panel.",
    "warning": "",
    "doc_url": "",
    "category": "Object",
}

import bpy
from bpy.props import StringProperty, BoolProperty, PointerProperty
from bpy.types import PropertyGroup, Panel, Scene, Operator
from mathutils import Vector
import os
import tempfile
import urllib.request
import pathlib

# --- PROPERTIES ---

class WorkflowProperties(PropertyGroup):
    """Properties for the Workflow Tools add-on, stored per-scene."""
    image_url: StringProperty(
        name="Image URL",
        description="Paste the URL of the image you want to download and pack",
        default="",
    )
    import_as_plane: BoolProperty(
        name="Import as Plane",
        description="If checked, automatically creates a plane with the fetched image applied as a texture",
        default=True,
    )

# --- OPERATORS ---

# region Asset Fetcher
class WORKFLOW_OT_fetch_asset(Operator):
    """Fetch an image from a URL, pack it, and optionally import it as a plane"""
    bl_idname = "workflow.fetch_asset"
    bl_label = "Fetch and Import Image"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        # Implementation from previous steps...
        tool_props = context.scene.workflow_tool_properties
        url = tool_props.image_url

        if not url:
            self.report({'ERROR'}, "URL field cannot be empty.")
            return {'CANCELLED'}

        temp_filepath = ""
        try:
            base_name = pathlib.Path(url).name
            if not base_name or len(base_name) > 50:
                base_name = "fetched_image.png"

            temp_dir = tempfile.gettempdir()
            temp_filepath = os.path.join(temp_dir, base_name)

            self.report({'INFO'}, f"Downloading image from: {url}")
            urllib.request.urlretrieve(url, temp_filepath)

        except (urllib.error.URLError, urllib.error.HTTPError) as e:
            self.report({'ERROR'}, f"Failed to fetch image. Check URL and connection. Error: {e}")
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
            return {'CANCELLED'}
        except Exception as e:
            self.report({'ERROR'}, f"An unexpected error occurred during download: {e}")
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
            return {'CANCELLED'}

        image = bpy.data.images.load(temp_filepath, check_existing=True)
        image.pack()
        os.remove(temp_filepath)
        self.report({'INFO'}, f"Image '{image.name}' fetched and packed successfully.")

        if tool_props.import_as_plane:
            suffix = pathlib.Path(image.name).suffix or ".png"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                temp_image_path = tmp.name

            image.filepath_raw = temp_image_path
            image.save()

            bpy.ops.import_image.to_plane(
                files=[{'name': os.path.basename(temp_image_path)}],
                directory=os.path.dirname(temp_image_path)
            )

            image.filepath_raw = ""
            os.remove(temp_image_path)
            self.report({'INFO'}, "Successfully imported image as a plane.")

        return {'FINISHED'}
# endregion

# region Quick Origin
class WORKFLOW_OT_origin_to_bottom(Operator):
    """Set object origin to the bottom-center of its bounding box, keeping the object in place"""
    bl_idname = "workflow.origin_to_bottom"
    bl_label = "Origin to Bottom Center"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.active_object.type == 'MESH'

    def execute(self, context):
        # Implementation from previous steps...
        obj = context.active_object
        matrix_world = obj.matrix_world
        bbox_corners_local = [Vector(corner) for corner in obj.bound_box]
        bbox_corners_world = [matrix_world @ corner for corner in bbox_corners_local]
        min_z_world = min(corner.z for corner in bbox_corners_world)
        center_x_world = sum(c.x for c in bbox_corners_world) / 8
        center_y_world = sum(c.y for c in bbox_corners_world) / 8
        bottom_center_world = Vector((center_x_world, center_y_world, min_z_world))
        original_cursor_location = context.scene.cursor.location.copy()
        context.scene.cursor.location = bottom_center_world
        bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
        context.scene.cursor.location = original_cursor_location
        self.report({'INFO'}, f"Moved origin for '{obj.name}' to its bottom center.")
        return {'FINISHED'}

class WORKFLOW_OT_origin_to_world_origin(Operator):
    """Set the object's origin to the world origin (0,0,0), keeping the object in place"""
    bl_idname = "workflow.origin_to_world_origin"
    bl_label = "Origin to World Origin"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def execute(self, context):
        # Implementation from previous steps...
        original_cursor_location = context.scene.cursor.location.copy()
        context.scene.cursor.location = (0, 0, 0)
        bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
        context.scene.cursor.location = original_cursor_location
        self.report({'INFO'}, f"Moved origin for '{context.active_object.name}' to world origin.")
        return {'FINISHED'}
# endregion

# region Quick Modifier Stack
class WORKFLOW_OT_apply_all_modifiers(Operator):
    """Applies all modifiers on the active object from top to bottom"""
    bl_idname = "workflow.apply_all_modifiers"
    bl_label = "Apply All Modifiers"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.type == 'MESH' and obj.modifiers

    def execute(self, context):
        obj = context.active_object
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        applied_count = 0
        for mod in obj.modifiers[:]:
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
                applied_count += 1
            except RuntimeError as e:
                self.report({'WARNING'}, f"Could not apply '{mod.name}': {e}")

        if applied_count > 0:
            self.report({'INFO'}, f"Applied {applied_count} modifier(s).")
        else:
            self.report({'INFO'}, "No modifiers were applied.")
        return {'FINISHED'}

class WORKFLOW_OT_remove_all_modifiers(Operator):
    """Removes all modifiers on the active object"""
    bl_idname = "workflow.remove_all_modifiers"
    bl_label = "Remove All Modifiers"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.modifiers

    def execute(self, context):
        obj = context.active_object
        removed_count = len(obj.modifiers)
        for mod in obj.modifiers[:]:
            obj.modifiers.remove(mod)
        self.report({'INFO'}, f"Removed {removed_count} modifier(s).")
        return {'FINISHED'}

class WORKFLOW_OT_toggle_viewport_modifiers(Operator):
    """Toggles viewport visibility for all modifiers"""
    bl_idname = "workflow.toggle_viewport_modifiers"
    bl_label = "Toggle Viewport Visibility"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.modifiers

    def execute(self, context):
        obj = context.active_object
        target_state = not any(mod.show_viewport for mod in obj.modifiers)
        for mod in obj.modifiers:
            mod.show_viewport = target_state
        status = "ON" if target_state else "OFF"
        self.report({'INFO'}, f"Set viewport visibility for all modifiers to {status}.")
        return {'FINISHED'}

class WORKFLOW_OT_toggle_render_modifiers(Operator):
    """Toggles render visibility for all modifiers"""
    bl_idname = "workflow.toggle_render_modifiers"
    bl_label = "Toggle Render Visibility"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.modifiers

    def execute(self, context):
        obj = context.active_object
        target_state = not any(mod.show_render for mod in obj.modifiers)
        for mod in obj.modifiers:
            mod.show_render = target_state
        status = "ON" if target_state else "OFF"
        self.report({'INFO'}, f"Set render visibility for all modifiers to {status}.")
        return {'FINISHED'}
# endregion

# --- UI PANELS ---

# region Main Panels
class WORKFLOW_PT_asset_fetcher(Panel):
    """Creates a Panel in the 3D view's sidebar for the Asset Fetcher"""
    bl_label = "Asset Fetcher"
    bl_idname = "WORKFLOW_PT_asset_fetcher"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Workflow'
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        tool_props = context.scene.workflow_tool_properties
        col = layout.column(align=True)
        col.prop(tool_props, "image_url")
        col.prop(tool_props, "import_as_plane")
        col.operator("workflow.fetch_asset", text="Fetch Image", icon='URL')

class WORKFLOW_PT_quick_origin(Panel):
    """Creates a Panel in the 3D view's sidebar for the Quick Origin Tool"""
    bl_label = "Quick Origin"
    bl_idname = "WORKFLOW_PT_quick_origin"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Workflow'
    bl_order = 1

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.operator("workflow.origin_to_bottom", text="To Bottom Center")
        col.operator("workflow.origin_to_world_origin", text="To World Origin")

class WORKFLOW_PT_quick_stack_manager(Panel):
    """Creates a Panel for quick modifier stack operations"""
    bl_label = "Quick Modifier Stack"
    bl_idname = "WORKFLOW_PT_quick_stack_manager"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Workflow'
    bl_order = 2

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def draw(self, context):
        layout = self.layout
        obj = context.active_object

        # Disable the panel if the object has no modifiers
        is_disabled = not obj.modifiers
        col = layout.column(align=True)
        col.enabled = not is_disabled

        if is_disabled:
            col.label(text="No modifiers on active object.")
            return

        row = col.row(align=True)
        row.operator("workflow.apply_all_modifiers", text="Apply All")
        row.operator("workflow.remove_all_modifiers", text="Remove All")
        row = col.row(align=True)
        row.operator("workflow.toggle_viewport_modifiers", text="Toggle Viewport")
        row.operator("workflow.toggle_render_modifiers", text="Toggle Render")

class WORKFLOW_PT_lighting_panel(Panel):
    """Creates a Panel for simplified lighting controls"""
    bl_label = "Global Lighting"
    bl_idname = "WORKFLOW_PT_lighting_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Workflow'
    bl_order = 3

    def draw_world_properties(self, layout, world):
        """Helper function to draw world properties"""
        box = layout.box()
        box.label(text="World Properties", icon='WORLD')
        if not world or not world.use_nodes:
            box.label(text="No World or nodes disabled.")
            return

        bg_node = world.node_tree.nodes.get('Background')
        if not bg_node:
            box.label(text="No 'Background' node in world shader.")
            return

        env_tex_node = None
        if 'Color' in bg_node.inputs and bg_node.inputs['Color'].is_linked:
            from_node = bg_node.inputs['Color'].links[0].from_node
            if isinstance(from_node, bpy.types.ShaderNodeTexEnvironment):
                env_tex_node = from_node

        if env_tex_node:
            col = box.column()
            col.label(text="HDRI Controls")
            col.prop(bg_node.inputs['Strength'], "default_value", text="Strength")
            if env_tex_node.image:
                col.template_ID(env_tex_node, "image", open="image.open")
            else:
                col.label(text="No HDRI image loaded.")
        else:
            col = box.column()
            col.label(text="Background Color")
            col.prop(bg_node.inputs['Color'], "default_value", text="")
            col.prop(bg_node.inputs['Strength'], "default_value", text="Strength")

    def draw_light_properties(self, layout, context):
        """Helper function to draw scene light properties"""
        box = layout.box()
        box.label(text="Scene Lights", icon='LIGHT')
        scene_lights = [obj for obj in context.scene.objects if obj.type == 'LIGHT']
        if not scene_lights:
            box.label(text="No lights in scene.")
            return

        for light_obj in scene_lights:
            row = box.row(align=True)
            # Make the name a button to select the light
            op = row.operator("object.select_pattern", text=light_obj.name, icon='LIGHT_DATA')
            op.pattern = light_obj.name
            op.extend = False

            light_data = light_obj.data
            row.prop(light_data, "color", text="")
            row.prop(light_data, "energy", text="E")
            row.prop(light_obj, "hide_viewport", text="", icon='HIDE_OFF' if not light_obj.hide_viewport else 'HIDE_ON', emboss=False)
            row.prop(light_obj, "hide_render", text="", icon='RESTRICT_RENDER_OFF' if not light_obj.hide_render else 'RESTRICT_RENDER_ON', emboss=False)

    def draw(self, context):
        layout = self.layout
        self.draw_world_properties(layout, context.scene.world)
        self.draw_light_properties(layout, context)
# endregion

# --- REGISTRATION ---

classes = (
    WorkflowProperties,
    WORKFLOW_OT_fetch_asset,
    WORKFLOW_OT_origin_to_bottom,
    WORKFLOW_OT_origin_to_world_origin,
    WORKFLOW_OT_apply_all_modifiers,
    WORKFLOW_OT_remove_all_modifiers,
    WORKFLOW_OT_toggle_viewport_modifiers,
    WORKFLOW_OT_toggle_render_modifiers,
    WORKFLOW_PT_asset_fetcher,
    WORKFLOW_PT_quick_origin,
    WORKFLOW_PT_quick_stack_manager,
    WORKFLOW_PT_lighting_panel,
)

def register():
    """Register all the add-on classes when the add-on is enabled."""
    for cls in classes:
        bpy.utils.register_class(cls)
    Scene.workflow_tool_properties = PointerProperty(type=WorkflowProperties)
    print("Registered Workflow Tools Add-on")

def unregister():
    """Unregister all the add-on classes when the add-on is disabled."""
    del Scene.workflow_tool_properties
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    print("Unregistered Workflow Tools Add-on")

if __name__ == "__main__":
    register()
