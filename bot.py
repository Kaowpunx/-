import discord
from discord.ext import commands
from discord import app_commands
import json
import os
from datetime import datetime
from collections import deque

# ==================== CONFIG ====================
BOT_TOKEN = "MTQ3OTQ2NTExMzcyMjU1MjM1MQ.G6zwIG.dceJrf-_Iyo0q1IHcJE--r3LQrybAnc2eUYJ18"  # ← ใส่ Token บอทของคุณ
LOG_CHANNEL_ID = None               # ← ใส่ Channel ID สำหรับ log (ไม่บังคับ)
# ================================================

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# State
current_user = None   # dict: {discord_user, name, admin_v, start_time, end_time, joined_at}
queue = deque()       # list of dicts
panel_message = None  # Message object ของ panel หลัก


# ─────────────────────────────────────────────
# EMBED BUILDER
# ─────────────────────────────────────────────
def build_panel_embed():
    embed = discord.Embed(
        title="🖥️  ระบบจองใช้งานเครื่อง Server",
        color=discord.Color.blurple(),
        timestamp=datetime.now()
    )

    if current_user:
        embed.add_field(
            name="🟢  ผู้ใช้งานปัจจุบัน",
            value=(
                f"👤 **ชื่อ:** {current_user['name']}\n"
                f"🛡️ **Admin:** V{current_user['admin_v']}\n"
                f"⏰ **ช่วงเวลา:** {current_user['start_time']} – {current_user['end_time']}\n"
                f"📅 **เข้าเมื่อ:** {current_user['joined_at']}"
            ),
            inline=False
        )
    else:
        embed.add_field(
            name="🟢  ผู้ใช้งานปัจจุบัน",
            value="✅  ว่าง — ยังไม่มีผู้ใช้งาน",
            inline=False
        )

    if queue:
        lines = []
        for i, u in enumerate(queue, 1):
            lines.append(
                f"`{i}.` **{u['name']}** (V{u['admin_v']})  ⏰ {u['start_time']} – {u['end_time']}"
            )
        embed.add_field(
            name=f"📋  คิวรอ ({len(queue)} คน)",
            value="\n".join(lines),
            inline=False
        )
    else:
        embed.add_field(name="📋  คิวรอ", value="— ไม่มีคิว —", inline=False)

    embed.set_footer(text="กดปุ่มด้านล่างเพื่อเข้า/ออกจากเครื่อง")
    return embed


def build_panel_view():
    view = PanelView()
    return view


# ─────────────────────────────────────────────
# MODAL: กรอกข้อมูลเข้าเครื่อง
# ─────────────────────────────────────────────
class EnterMachineModal(discord.ui.Modal, title="📋  กรอกข้อมูลการใช้งานเครื่อง"):
    name_input = discord.ui.TextInput(
        label="ชื่อของคุณ",
        placeholder="เช่น สมชาย ใจดี",
        required=True,
        max_length=50
    )
    admin_v_input = discord.ui.TextInput(
        label="Admin V เท่าไหร่ (ตัวเลข)",
        placeholder="เช่น 1 หรือ 2 หรือ 3",
        required=True,
        max_length=5
    )
    start_time_input = discord.ui.TextInput(
        label="เวลาเริ่มใช้งาน",
        placeholder="เช่น 14:00",
        required=True,
        max_length=10
    )
    end_time_input = discord.ui.TextInput(
        label="เวลาสิ้นสุดการใช้งาน",
        placeholder="เช่น 16:00",
        required=True,
        max_length=10
    )

    async def on_submit(self, interaction: discord.Interaction):
        global current_user, panel_message

        data = {
            "discord_user": interaction.user,
            "name": self.name_input.value.strip(),
            "admin_v": self.admin_v_input.value.strip(),
            "start_time": self.start_time_input.value.strip(),
            "end_time": self.end_time_input.value.strip(),
            "joined_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        }

        if current_user is None:
            # ว่างอยู่ → เข้าได้เลย
            current_user = data
            msg = (
                f"✅  **{data['name']}** (V{data['admin_v']}) เข้าใช้งานเครื่องแล้ว!\n"
                f"⏰ ช่วงเวลา: **{data['start_time']} – {data['end_time']}**"
            )
            color = discord.Color.green()
        else:
            # มีคนใช้อยู่ → เข้าคิว
            queue.append(data)
            pos = len(queue)
            msg = (
                f"⏳  **{data['name']}** (V{data['admin_v']}) ถูกเพิ่มเข้าคิวอันดับที่ **{pos}** แล้ว!\n"
                f"⏰ ช่วงเวลา: **{data['start_time']} – {data['end_time']}**\n"
                f"กรุณารอให้ **{current_user['name']}** ออกจากเครื่องก่อน"
            )
            color = discord.Color.orange()

        await interaction.response.send_message(msg, ephemeral=True)

        # อัปเดต panel
        if panel_message:
            try:
                await panel_message.edit(embed=build_panel_embed(), view=build_panel_view())
            except Exception:
                pass

        # Log
        await send_log(interaction.guild, f"🔵 **เข้าเครื่อง** — {data['name']} (V{data['admin_v']})  ⏰ {data['start_time']}–{data['end_time']}")


# ─────────────────────────────────────────────
# VIEW: ปุ่มบน Panel
# ─────────────────────────────────────────────
class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🖥️  เข้าใช้งานเครื่อง", style=discord.ButtonStyle.primary, custom_id="btn_enter")
    async def enter_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        # ตรวจว่าคนนี้อยู่ใน queue หรือกำลังใช้อยู่แล้วหรือเปล่า
        if current_user and current_user["discord_user"].id == interaction.user.id:
            await interaction.response.send_message("⚠️  คุณกำลังใช้งานเครื่องอยู่แล้ว!", ephemeral=True)
            return
        for u in queue:
            if u["discord_user"].id == interaction.user.id:
                pos = list(queue).index(u) + 1
                await interaction.response.send_message(f"⚠️  คุณอยู่ในคิวอันดับที่ **{pos}** อยู่แล้ว!", ephemeral=True)
                return

        await interaction.response.send_modal(EnterMachineModal())

    @discord.ui.button(label="🚪  ออกจากเครื่อง", style=discord.ButtonStyle.danger, custom_id="btn_exit")
    async def exit_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        global current_user

        if current_user is None:
            await interaction.response.send_message("⚠️  ไม่มีผู้ใช้งานเครื่องอยู่ในขณะนี้", ephemeral=True)
            return

        # อนุญาตให้ตัวเองหรือ admin ออกได้
        is_self = current_user["discord_user"].id == interaction.user.id
        is_admin = interaction.user.guild_permissions.administrator

        if not is_self and not is_admin:
            await interaction.response.send_message("⚠️  คุณไม่สามารถออกแทนผู้อื่นได้", ephemeral=True)
            return

        old_name = current_user["name"]
        old_v = current_user["admin_v"]

        if queue:
            # ดึงคนถัดไปจากคิว
            next_user = queue.popleft()
            current_user = next_user
            notify_msg = (
                f"🔔  <@{next_user['discord_user'].id}> ถึงคิวของคุณแล้ว!\n"
                f"**{next_user['name']}** (V{next_user['admin_v']}) สามารถเริ่มใช้งานเครื่องได้เลย 🎉"
            )
            await interaction.channel.send(notify_msg)
        else:
            current_user = None

        await interaction.response.send_message(
            f"✅  **{old_name}** (V{old_v}) ออกจากเครื่องแล้ว", ephemeral=True
        )

        # อัปเดต panel
        if panel_message:
            try:
                await panel_message.edit(embed=build_panel_embed(), view=build_panel_view())
            except Exception:
                pass

        await send_log(interaction.guild, f"🔴 **ออกจากเครื่อง** — {old_name} (V{old_v})")

    @discord.ui.button(label="❌  ถอนตัวออกจากคิว", style=discord.ButtonStyle.secondary, custom_id="btn_cancel_queue")
    async def cancel_queue_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        for u in list(queue):
            if u["discord_user"].id == interaction.user.id:
                queue.remove(u)
                await interaction.response.send_message("✅  ถอนตัวออกจากคิวเรียบร้อยแล้ว", ephemeral=True)
                if panel_message:
                    try:
                        await panel_message.edit(embed=build_panel_embed(), view=build_panel_view())
                    except Exception:
                        pass
                return
        await interaction.response.send_message("⚠️  คุณไม่ได้อยู่ในคิว", ephemeral=True)


# ─────────────────────────────────────────────
# LOG HELPER
# ─────────────────────────────────────────────
async def send_log(guild, message):
    if LOG_CHANNEL_ID and guild:
        ch = guild.get_channel(LOG_CHANNEL_ID)
        if ch:
            ts = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
            await ch.send(f"`[{ts}]` {message}")


# ─────────────────────────────────────────────
# SLASH COMMAND: /setup
# ─────────────────────────────────────────────
@bot.tree.command(name="setup", description="สร้างแผงควบคุมระบบจองเครื่อง Server")
@app_commands.checks.has_permissions(administrator=True)
async def setup(interaction: discord.Interaction):
    global panel_message
    embed = build_panel_embed()
    view = build_panel_view()
    await interaction.response.send_message("✅  สร้างแผงควบคุมแล้ว!", ephemeral=True)
    panel_message = await interaction.channel.send(embed=embed, view=view)


@setup.error
async def setup_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("❌  คุณต้องเป็น Administrator เพื่อใช้คำสั่งนี้", ephemeral=True)


# ─────────────────────────────────────────────
# SLASH COMMAND: /status (ดูสถานะ)
# ─────────────────────────────────────────────
@bot.tree.command(name="status", description="ดูสถานะการใช้งานเครื่องปัจจุบัน")
async def status(interaction: discord.Interaction):
    await interaction.response.send_message(embed=build_panel_embed(), ephemeral=True)


# ─────────────────────────────────────────────
# BOT EVENTS
# ─────────────────────────────────────────────
@bot.event
async def on_ready():
    print(f"✅  Bot พร้อมใช้งาน: {bot.user} (ID: {bot.user.id})")
    try:
        synced = await bot.tree.sync()
        print(f"🔄  Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"❌  Sync error: {e}")
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="🖥️ ระบบจองเครื่อง Server"
        )
    )


# ─────────────────────────────────────────────
# RUN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    bot.run(BOT_TOKEN)
