# bl_info is a dictionary that contains metadata about the add-on.
bl_info = {
    "name": "Workflow Tools",
    "author": "Jules",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > Workflow",
    "description": "A collection of tools to improve workflow, including an asset fetcher and a quick origin tool.",
    "warning": "",
    "doc_url": "", # Replace with actual URL if you have one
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

class WORKFLOW_OT_fetch_asset(Operator):
    """Fetch an image from a URL, pack it, and optionally import it as a plane"""
    bl_idname = "workflow.fetch_asset"
    bl_label = "Fetch and Import Image"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        tool_props = context.scene.workflow_tool_properties
        url = tool_props.image_url

        if not url:
            self.report({'ERROR'}, "URL field cannot be empty.")
            return {'CANCELLED'}

        temp_filepath = ""
        try:
            # Generate a sanitized filename from the URL to use for the temp file and image data-block
            base_name = pathlib.Path(url).name
            if not base_name or len(base_name) > 50: # Basic sanitization
                base_name = "fetched_image.png" # Default name if URL is unusual

            # Create a temporary file to store the downloaded image
            temp_dir = tempfile.gettempdir()
            temp_filepath = os.path.join(temp_dir, base_name)

            # Download the image using urllib
            self.report({'INFO'}, f"Downloading image from: {url}")
            urllib.request.urlretrieve(url, temp_filepath)

        except (urllib.error.URLError, urllib.error.HTTPError) as e:
            self.report({'ERROR'}, f"Failed to fetch image. Check URL and connection. Error: {e}")
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
            return {'CANCELLED'}
        except Exception as e:
            self.report({'ERROR'}, f"An unexpected error occurred during download: {e}")
            # Clean up temp file if it exists
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
            return {'CANCELLED'}

        # Load the downloaded image into Blender
        image = bpy.data.images.load(temp_filepath, check_existing=True)
        # Pack the image into the .blend file so it's saved with the project
        image.pack()

        # Clean up the temporary file from the disk
        os.remove(temp_filepath)

        self.report({'INFO'}, f"Image '{image.name}' fetched and packed successfully.")

        if tool_props.import_as_plane:
            # The 'import_image.to_plane' operator needs a filepath to work.
            # As a workaround, we save the packed image to a new temporary file,
            # run the operator, and then delete that file.

            # Create a new temp file path with the correct extension
            suffix = pathlib.Path(image.name).suffix or ".png"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                temp_image_path = tmp.name

            # Save the packed image data to this new temp file
            image.filepath_raw = temp_image_path
            image.save()

            # Execute the import as plane operator
            bpy.ops.import_image.to_plane(
                files=[{'name': os.path.basename(temp_image_path)}],
                directory=os.path.dirname(temp_image_path)
            )

            # Clean up the temporary resources
            image.filepath_raw = "" # Reset the image's internal filepath
            os.remove(temp_image_path)

            self.report({'INFO'}, "Successfully imported image as a plane.")

        return {'FINISHED'}


class WORKFLOW_OT_origin_to_bottom(Operator):
    """Set object origin to the bottom-center of its bounding box, keeping the object in place"""
    bl_idname = "workflow.origin_to_bottom"
    bl_label = "Origin to Bottom Center"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        # This operator only makes sense for objects with mesh data
        return context.active_object is not None and context.active_object.type == 'MESH'

    def execute(self, context):
        obj = context.active_object

        # To correctly calculate the world-space bottom, we use the object's world matrix
        matrix_world = obj.matrix_world

        # Get the 8 corners of the bounding box in local space
        bbox_corners_local = [Vector(corner) for corner in obj.bound_box]

        # Transform corners to world space to find the true bottom
        bbox_corners_world = [matrix_world @ corner for corner in bbox_corners_local]

        # Find the lowest Z value in world space
        min_z_world = min(corner.z for corner in bbox_corners_world)

        # Calculate the center of the bounding box in world space
        center_x_world = sum(c.x for c in bbox_corners_world) / 8
        center_y_world = sum(c.y for c in bbox_corners_world) / 8

        # This is the target location for the new origin
        bottom_center_world = Vector((center_x_world, center_y_world, min_z_world))

        # Save the current 3D cursor location to restore it later
        original_cursor_location = context.scene.cursor.location.copy()

        # Move the 3D cursor to the target location
        context.scene.cursor.location = bottom_center_world

        # Use the 'origin_set' operator, which moves the origin to the 3D cursor's position
        bpy.ops.object.origin_set(type='ORIGIN_CURSOR')

        # Restore the 3D cursor to its original position to not disrupt the user's workflow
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
        # This operator can work on any object type
        return context.active_object is not None

    def execute(self, context):
        obj = context.active_object

        # Save, move, operate, restore cursor pattern
        original_cursor_location = context.scene.cursor.location.copy()
        context.scene.cursor.location = (0, 0, 0)
        bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
        context.scene.cursor.location = original_cursor_location

        self.report({'INFO'}, f"Moved origin for '{obj.name}' to world origin.")
        return {'FINISHED'}


# --- UI PANELS ---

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

        # Add buttons for the operators with descriptive tooltips
        col.operator("workflow.origin_to_bottom", text="To Bottom Center")
        col.operator("workflow.origin_to_world_origin", text="To World Origin")


# --- REGISTRATION ---

# List of all classes that need to be registered for Blender to use them
classes = (
    WorkflowProperties,
    WORKFLOW_OT_fetch_asset,
    WORKFLOW_OT_origin_to_bottom,
    WORKFLOW_OT_origin_to_world_origin,
    WORKFLOW_PT_asset_fetcher,
    WORKFLOW_PT_quick_origin,
)

def register():
    """Register all the add-on classes when the add-on is enabled."""
    for cls in classes:
        bpy.utils.register_class(cls)

    # Add the property group to the Scene type, making it accessible via context.scene.workflow_tool_properties
    Scene.workflow_tool_properties = PointerProperty(type=WorkflowProperties)
    print("Registered Workflow Tools Add-on")


def unregister():
    """Unregister all the add-on classes when the add-on is disabled."""
    # Delete the property group from the Scene type
    del Scene.workflow_tool_properties

    # Unregister in reverse order to prevent errors
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    print("Unregistered Workflow Tools Add-on")


# This allows the script to be run directly in Blender's Text Editor
# for quick testing without having to install it.
if __name__ == "__main__":
    register()
