import asyncio
import logging
import os
import re
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("tigercloud")

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("DISCORD_GUILD_ID", "").strip()
THUMBNAIL = Path(os.getenv("THUMBNAIL_PATH", "1796015524123.jpg"))
PREFIX = "tigercloud-"
NAME_PATTERN = re.compile(r"[a-z][a-z0-9-]{0,30}\Z")
IMAGES = {
    "Ubuntu 24.04": "images:ubuntu/24.04",
    "Ubuntu 22.04": "images:ubuntu/22.04",
    "Debian 12": "images:debian/12",
}


class TigerCloud(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="tc!", intents=discord.Intents.default(), owner_id=1320732831424450561)

    async def setup_hook(self):
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()

    async def on_ready(self):
        log.info("Connected as %s", self.user)
        print("KODARI_READY", flush=True)


bot = TigerCloud()


def embed(title: str, description: str, *, error: bool = False) -> discord.Embed:
    result = discord.Embed(title=title, description=description, color=discord.Color.red() if error else discord.Color.orange())
    result.set_footer(text="TigerCloud • Made by Tiger_God947")
    if THUMBNAIL.is_file():
        result.set_thumbnail(url="attachment://tigercloud-thumbnail" + THUMBNAIL.suffix.lower())
    return result


async def respond(interaction: discord.Interaction, title: str, description: str, *, error: bool = False):
    card = embed(title, description, error=error)
    file = discord.File(THUMBNAIL, filename="tigercloud-thumbnail" + THUMBNAIL.suffix.lower()) if THUMBNAIL.is_file() else None
    await interaction.followup.send(embed=card, file=file, ephemeral=True)


async def run_lxc(*args: str, timeout: int = 300) -> str:
    try:
        process = await asyncio.create_subprocess_exec(
            "lxc", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
    except FileNotFoundError as exc:
        raise RuntimeError("The LXD client `lxc` was not found on the bot host.") from exc
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError as exc:
        process.kill()
        await process.communicate()
        raise RuntimeError("The LXD command timed out. Check LXD for the operation's final state.") from exc
    if process.returncode:
        detail = stderr.decode(errors="replace").strip() or "Unknown LXD error"
        raise RuntimeError(detail[:1200])
    return stdout.decode(errors="replace").strip()


def instance_name(name: str) -> str:
    if not NAME_PATTERN.fullmatch(name) or name.endswith("-"):
        raise ValueError("Use 1–31 lowercase letters, digits or hyphens, starting with a letter and not ending with a hyphen.")
    return PREFIX + name


def admin_only():
    return app_commands.checks.has_permissions(administrator=True)


@bot.tree.command(name="deploy", description="Deploy a TigerCloud LXD container")
@app_commands.guild_only()
@admin_only()
@app_commands.describe(name="A lowercase name for the instance", image="Operating system image", cpu="CPU cores", memory_gb="Memory in GiB")
@app_commands.choices(image=[app_commands.Choice(name=name, value=value) for name, value in IMAGES.items()])
async def deploy(interaction: discord.Interaction, name: str, image: app_commands.Choice[str], cpu: app_commands.Range[int, 1, 32], memory_gb: app_commands.Range[int, 1, 128]):
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        full_name = instance_name(name)
        await run_lxc("launch", image.value, full_name, "-c", f"limits.cpu={cpu}", "-c", f"limits.memory={memory_gb}GiB")
        info = await run_lxc("info", full_name, timeout=30)
        await respond(interaction, "Instance deployed", f"**{full_name}** was created.\nImage: `{image.name}`\nCPU: `{cpu}` • RAM: `{memory_gb} GiB`\n\n```{info[:1200]}```")
    except (ValueError, RuntimeError) as exc:
        await respond(interaction, "Deployment failed", str(exc), error=True)


@bot.tree.command(name="instances", description="List TigerCloud LXD instances")
@app_commands.guild_only()
@admin_only()
async def instances(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        import json
        data = json.loads(await run_lxc("list", "--format=json", timeout=30))
        lines = [f"`{item['name']}` — {item['status']}" for item in data if item['name'].startswith(PREFIX)]
        text = "\n".join(lines) or "No TigerCloud instances found."
        await respond(interaction, "TigerCloud instances", text[:3800])
    except (RuntimeError, ValueError, KeyError) as exc:
        await respond(interaction, "Could not list instances", str(exc), error=True)


@bot.tree.command(name="instance", description="Inspect a TigerCloud LXD instance")
@app_commands.guild_only()
@admin_only()
async def instance(interaction: discord.Interaction, name: str):
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        full_name = instance_name(name)
        output = await run_lxc("info", full_name, timeout=30)
        await respond(interaction, full_name, f"```{output[:3500]}```")
    except (ValueError, RuntimeError) as exc:
        await respond(interaction, "Could not inspect instance", str(exc), error=True)


@bot.tree.command(name="delete", description="Permanently delete a TigerCloud instance")
@app_commands.guild_only()
@admin_only()
@app_commands.describe(name="Instance name without the tigercloud- prefix", confirm="Type DELETE to confirm permanent deletion")
async def delete(interaction: discord.Interaction, name: str, confirm: str):
    await interaction.response.defer(ephemeral=True, thinking=True)
    if confirm != "DELETE":
        await respond(interaction, "Deletion cancelled", "Type `DELETE` in the confirmation field.", error=True)
        return
    try:
        full_name = instance_name(name)
        await run_lxc("delete", full_name, "--force")
        await respond(interaction, "Instance deleted", f"Permanently deleted `{full_name}`.")
    except (ValueError, RuntimeError) as exc:
        await respond(interaction, "Deletion failed", str(exc), error=True)


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        message = "You need the Administrator permission to use this command."
    elif isinstance(error, app_commands.NoPrivateMessage):
        message = "This command can only be used in a server."
    else:
        log.error("Command failed", exc_info=(type(error), error, error.__traceback__))
        message = "The command failed unexpectedly. Check the bot logs."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


if __name__ == "__main__":
    if not TOKEN or TOKEN == "your_discord_bot_token_here":
        raise SystemExit("Set DISCORD_TOKEN in .env before starting the bot.")
    if GUILD_ID and not GUILD_ID.isdigit():
        raise SystemExit("DISCORD_GUILD_ID must be a numeric Discord server ID.")
    bot.run(TOKEN, log_handler=None)