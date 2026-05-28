import discord
from discord import app_commands
import sqlite3
import os
from datetime import datetime, timezone, timedelta
from mcrcon import MCRcon

# ==============================
# КОНФИГУРАЦИЯ (через переменные окружения на Railway)
# ==============================
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID"))
CHANNEL_ID = int(os.getenv("CHANNEL_ID"))
RCON_HOST = os.getenv("RCON_HOST")
RCON_PORT = int(os.getenv("RCON_PORT"))
RCON_PASSWORD = os.getenv("RCON_PASSWORD")
MIN_ACCOUNT_AGE_DAYS = 30

# ==============================
# БАЗА ДАННЫХ
# ==============================
conn = sqlite3.connect("whitelist.db")
cursor = conn.cursor()
cursor.execute("""
    CREATE TABLE IF NOT EXISTS registrations (
        discord_id   TEXT PRIMARY KEY,
        minecraft_nick TEXT UNIQUE NOT NULL,
        registered_at  TEXT NOT NULL
    )
""")
conn.commit()

# ==============================
# БОТ
# ==============================
intents = discord.Intents.default()
intents.members = True
bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)


@bot.event
async def on_ready():
    await tree.sync(guild=discord.Object(id=GUILD_ID))
    print(f"Бот запущен: {bot.user} | Сервер ID: {GUILD_ID}")


@tree.command(
    name="whitelist",
    description="Добавить себя в whitelist Minecraft сервера",
    guild=discord.Object(id=GUILD_ID)
)
@app_commands.describe(nickname="Ваш никнейм в Minecraft (точно как в лицензии)")
async def whitelist_cmd(interaction: discord.Interaction, nickname: str):

    # 1. Проверка канала
    if interaction.channel_id != CHANNEL_ID:
        await interaction.response.send_message(
            "❌ Эта команда работает только в специальном канале для регистрации.",
            ephemeral=True
        )
        return

    # 2. Проверка возраста аккаунта Discord
    account_age = datetime.now(timezone.utc) - interaction.user.created_at
    if account_age < timedelta(days=MIN_ACCOUNT_AGE_DAYS):
        days_left = MIN_ACCOUNT_AGE_DAYS - account_age.days
        await interaction.response.send_message(
            f"❌ Ваш Discord аккаунт слишком новый.\n"
            f"Требуется возраст аккаунта: **{MIN_ACCOUNT_AGE_DAYS} дней**\n"
            f"До регистрации осталось: **{days_left} дн.**",
            ephemeral=True
        )
        return

    # 3. Проверка — уже зарегистрирован этот Discord аккаунт?
    cursor.execute(
        "SELECT minecraft_nick FROM registrations WHERE discord_id = ?",
        (str(interaction.user.id),)
    )
    existing_discord = cursor.fetchone()
    if existing_discord:
        await interaction.response.send_message(
            f"❌ Ваш Discord аккаунт уже привязан к нику **{existing_discord[0]}**.\n"
            f"Один Discord аккаунт — один Minecraft ник.",
            ephemeral=True
        )
        return

    # 4. Проверка — уже занят этот Minecraft ник?
    cursor.execute(
        "SELECT discord_id FROM registrations WHERE minecraft_nick = ?",
        (nickname,)
    )
    existing_nick = cursor.fetchone()
    if existing_nick:
        await interaction.response.send_message(
            f"❌ Никнейм **{nickname}** уже зарегистрирован другим пользователем.",
            ephemeral=True
        )
        return

    # 5. Добавление в whitelist через RCON
    await interaction.response.defer(ephemeral=True)
    try:
        with MCRcon(RCON_HOST, RCON_PASSWORD, port=RCON_PORT) as rcon:
            result = rcon.command(f"whitelist add {nickname}")
    except Exception as e:
        print(f"[RCON ERROR] {e}")
        await interaction.followup.send(
            "❌ Не удалось подключиться к серверу. Попробуйте позже или обратитесь к администратору.",
            ephemeral=True
        )
        return

    # 6. Сохранение в базу
    cursor.execute(
        "INSERT INTO registrations (discord_id, minecraft_nick, registered_at) VALUES (?, ?, ?)",
        (str(interaction.user.id), nickname, datetime.now(timezone.utc).isoformat())
    )
    conn.commit()

    await interaction.followup.send(
        f"✅ **{nickname}** успешно добавлен в whitelist!\n"
        f"Добро пожаловать на сервер WindWork!",
        ephemeral=True
    )
    print(f"[WHITELIST] {interaction.user} ({interaction.user.id}) → {nickname}")


bot.run(TOKEN)
