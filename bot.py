import discord
from discord import app_commands
from discord.ext import commands
import requests
import os
import datetime
from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))

intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)

GUILD_ID = discord.Object(id=1495076111619719289)

gpt_enabled = True
spam_enabled = True
history = {}
logs = []

def log(action, user, detail=""):
    entry = f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {action} | {user} | {detail}"
    logs.append(entry)
    print(entry)

def is_owner():
    async def predicate(interaction: discord.Interaction):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Только владелец может использовать эту команду.", ephemeral=True)
            return False
        return True
    return app_commands.check(predicate)

def is_owner_or_moder():
    async def predicate(interaction: discord.Interaction):
        if interaction.user.id == OWNER_ID:
            return True
        moder_role = discord.utils.get(interaction.guild.roles, name="Moder")
        if moder_role and moder_role in interaction.user.roles:
            return True
        await interaction.response.send_message("❌ Нужна роль **Moder** или **Owner**.", ephemeral=True)
        return False
    return app_commands.check(predicate)

def is_owner_moder_or_helper():
    async def predicate(interaction: discord.Interaction):
        if interaction.user.id == OWNER_ID:
            return True
        for role_name in ("Moder", "Helper"):
            role = discord.utils.get(interaction.guild.roles, name=role_name)
            if role and role in interaction.user.roles:
                return True
        await interaction.response.send_message("❌ Нужна роль **Helper**, **Moder** или **Owner**.", ephemeral=True)
        return False
    return app_commands.check(predicate)

class ControlPanel(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def get_embed(self):
        embed = discord.Embed(title="🎛️ Панель управления", color=0x2b2d31)
        embed.add_field(name="🤖 GPT", value="✅ Включён" if gpt_enabled else "❌ Выключен", inline=True)
        embed.add_field(name="📨 Spam", value="✅ Включён" if spam_enabled else "❌ Выключен", inline=True)
        embed.add_field(name="📋 Логов", value=str(len(logs)), inline=True)
        return embed

    @discord.ui.button(label="GPT Вкл/Выкл", style=discord.ButtonStyle.primary, emoji="🤖")
    async def toggle_gpt(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Нет доступа.", ephemeral=True)
            return
        global gpt_enabled
        gpt_enabled = not gpt_enabled
        log("TOGGLE GPT", interaction.user, str(gpt_enabled))
        await interaction.response.edit_message(embed=self.get_embed(), view=self)

    @discord.ui.button(label="Spam Вкл/Выкл", style=discord.ButtonStyle.primary, emoji="📨")
    async def toggle_spam(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Нет доступа.", ephemeral=True)
            return
        global spam_enabled
        spam_enabled = not spam_enabled
        log("TOGGLE SPAM", interaction.user, str(spam_enabled))
        await interaction.response.edit_message(embed=self.get_embed(), view=self)

    @discord.ui.button(label="Логи", style=discord.ButtonStyle.secondary, emoji="📋")
    async def show_logs(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Нет доступа.", ephemeral=True)
            return
        if not logs:
            await interaction.response.send_message("📋 Логи пусты.", ephemeral=True)
            return
        text = "\n".join(logs[-20:])
        await interaction.response.send_message(f"```\n{text}\n```", ephemeral=True)

    @discord.ui.button(label="Очистить логи", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def clear_logs(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Нет доступа.", ephemeral=True)
            return
        logs.clear()
        await interaction.response.edit_message(embed=self.get_embed(), view=self)

@bot.event
async def on_ready():
    bot.add_view(VerifyView())  # Регистрируем кнопку при запуске
    bot.tree.copy_global_to(guild=GUILD_ID)
    synced = await bot.tree.sync(guild=GUILD_ID)
    print(f"Bot ready: {bot.user}")
    print(f"Owner ID: {OWNER_ID}")
    print(f"Synced commands: {len(synced)}")

@bot.event
async def on_member_join(member):
    log("JOIN", member, member.guild.name)
    # Отправляем в канал верификации
    verify_channel = discord.utils.get(member.guild.channels, name="verefi")
    if verify_channel:
        embed = discord.Embed(
            title="👋 Добро пожаловать!",
            description=f"{member.mention}, поставь реакцию 👍 ниже чтобы получить доступ к серверу.",
            color=0x5865F2
        )
        msg = await verify_channel.send(embed=embed)
        await msg.add_reaction("👍")

@bot.event
async def on_member_remove(member):
    log("LEAVE", member, member.guild.name)

VERIFY_MESSAGE_ID = 1495320380284604477

# Хранилище капч: user_id -> код
captcha_codes = {}

def generate_captcha_image(code: str) -> discord.File:
    """Генерация картинки с капчей"""
    width, height = 200, 80
    img = Image.new('RGB', (width, height), color=(30, 30, 30))
    draw = ImageDraw.Draw(img)

    # Шум на фоне
    for _ in range(500):
        x = random.randint(0, width)
        y = random.randint(0, height)
        draw.point((x, y), fill=(random.randint(80, 150), random.randint(80, 150), random.randint(80, 150)))

    # Линии помехи
    for _ in range(5):
        x1, y1 = random.randint(0, width), random.randint(0, height)
        x2, y2 = random.randint(0, width), random.randint(0, height)
        draw.line([(x1, y1), (x2, y2)], fill=(random.randint(100, 200), random.randint(100, 200), random.randint(100, 200)), width=1)

    # Текст
    try:
        font = ImageFont.truetype("arial.ttf", 40)
    except:
        font = ImageFont.load_default()

    for i, char in enumerate(code):
        x = 15 + i * 30 + random.randint(-3, 3)
        y = random.randint(10, 25)
        color = (random.randint(180, 255), random.randint(180, 255), random.randint(180, 255))
        draw.text((x, y), char, font=font, fill=color)

    # Размытие
    img = img.filter(ImageFilter.SMOOTH)

    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return discord.File(buf, filename="captcha.png")

class CaptchaModal(discord.ui.Modal, title="Введи текст с картинки"):
    answer = discord.ui.TextInput(label="Код с картинки", placeholder="Введи символы", max_length=6)

    async def on_submit(self, interaction: discord.Interaction):
        user_id = interaction.user.id
        expected = captcha_codes.get(user_id, "")

        if self.answer.value.upper() == expected.upper():
            captcha_codes.pop(user_id, None)
            guild = interaction.guild
            verify_role = discord.utils.get(guild.roles, name="Verefi")
            if not verify_role:
                await interaction.response.send_message("❌ Роль Verefi не найдена.", ephemeral=True)
                return
            try:
                await interaction.user.add_roles(verify_role)
                log("VERIFY", interaction.user, "капча пройдена")
                await interaction.response.send_message("✅ Верификация пройдена! Добро пожаловать!", ephemeral=True)
            except discord.Forbidden:
                await interaction.response.send_message("❌ У бота нет прав выдавать роли.", ephemeral=True)
        else:
            captcha_codes.pop(user_id, None)
            await interaction.response.send_message("❌ Неверный код! Нажми кнопку снова.", ephemeral=True)

class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Verify", style=discord.ButtonStyle.success, emoji="✅", custom_id="verify_button")
    async def verify_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.user
        guild = interaction.guild

        verify_role = discord.utils.get(guild.roles, name="Verefi")
        if verify_role and verify_role in member.roles:
            await interaction.response.send_message("✅ Ты уже верифицирован!", ephemeral=True)
            return

        # Генерируем капчу
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=5))
        captcha_codes[member.id] = code
        captcha_file = generate_captcha_image(code)

        await interaction.response.send_message(
            "🔐 Введи текст с картинки для верификации:",
            file=captcha_file,
            view=CaptchaAnswerView(),
            ephemeral=True
        )

class CaptchaAnswerView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)

    @discord.ui.button(label="Ввести код", style=discord.ButtonStyle.primary, emoji="⌨️")
    async def enter_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CaptchaModal())

@bot.event
async def on_raw_reaction_add(payload):
    pass  # Больше не используется

@bot.event
async def on_message_delete(message):
    if not message.author.bot:
        log("DELETE MSG", message.author, f"#{message.channel.name}: {message.content[:50]}")

@bot.tree.command(name="setupverify", description="Настроить права роли Verefi на все каналы (только Owner)")
@is_owner()
async def setupverify(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild

    verify_role = discord.utils.get(guild.roles, name="Verefi")
    if not verify_role:
        await interaction.followup.send("❌ Роль Verefi не найдена.", ephemeral=True)
        return

    count = 0
    for channel in guild.channels:
        try:
            await channel.set_permissions(verify_role,
                view_channel=True,
                read_message_history=True,
                send_messages=True,
                connect=True,
                speak=True
            )
            count += 1
        except Exception:
            pass

    await interaction.followup.send(f"✅ Права выставлены на {count} каналов для роли Verefi.", ephemeral=True)

@bot.tree.command(name="sendverify", description="Отправить сообщение верификации (только Owner)")
@is_owner()
async def sendverify(interaction: discord.Interaction):
    embed = discord.Embed(
        title="✅ Верификация",
        description="Нажми кнопку ниже чтобы получить доступ к серверу!",
        color=0x57F287
    )
    await interaction.channel.send(embed=embed, view=VerifyView())
    await interaction.response.send_message("✅ Сообщение отправлено.", ephemeral=True)

@bot.tree.command(name="panel", description="Панель управления ботом")
@is_owner()
async def panel(interaction: discord.Interaction):
    view = ControlPanel()
    await interaction.response.send_message(embed=view.get_embed(), view=view, ephemeral=True)

@bot.tree.command(name="gpt", description="Задай вопрос AI")
@app_commands.describe(question="Твой вопрос")
async def gpt(interaction: discord.Interaction, question: str):
    if not gpt_enabled:
        await interaction.response.send_message("❌ AI сейчас выключен.", ephemeral=True)
        return
    log("AI", interaction.user, question[:50])
    await interaction.response.defer()
    
    # Простые ответы на популярные вопросы
    q = question.lower()
    if "привет" in q or "hello" in q:
        reply = "Привет! Как дела?"
    elif "как дела" in q:
        reply = "Всё отлично! А у тебя как?"
    elif "что делаешь" in q:
        reply = "Отвечаю на вопросы в Discord 🤖"
    elif "спасибо" in q:
        reply = "Пожалуйста! Рад помочь 😊"
    elif "время" in q:
        reply = f"Сейчас {datetime.datetime.now().strftime('%H:%M')}"
    elif "погода" in q:
        reply = "Я не могу проверить погоду, но надеюсь у тебя хорошая!"
    elif "python" in q or "код" in q:
        reply = "Python — отличный язык программирования! Что именно хочешь узнать?"
    elif "игра" in q or "game" in q:
        reply = "Какие игры тебе нравятся? Я могу поговорить о многих!"
    else:
        replies = [
            "Интересный вопрос! Расскажи подробнее.",
            "Хм, дай мне подумать... А что ты сам думаешь?",
            "Это сложная тема. Можешь уточнить?",
            "Отличный вопрос! Я бы хотел узнать больше деталей.",
            "Интересно! А как ты к этому пришёл?"
        ]
        import random
        reply = random.choice(replies)
    
    embed = discord.Embed(description=reply, color=0x5865F2)
    embed.set_author(name=f"Вопрос: {question[:100]}")
    embed.set_footer(text=f"Спросил: {interaction.user.display_name}")
    await interaction.followup.send(embed=embed)

@bot.tree.command(name="clear_history", description="Очистить историю GPT диалога")
async def clear_history(interaction: discord.Interaction):
    history.pop(interaction.user.id, None)
    await interaction.response.send_message("✅ История очищена.", ephemeral=True)

@bot.tree.command(name="spam", description="Спамить пользователя (только Owner)")
@app_commands.describe(user="Кого спамить", count="Сколько раз (макс 20)")
@is_owner()
async def spam(interaction: discord.Interaction, user: discord.Member, count: int):
    if not spam_enabled:
        await interaction.response.send_message("❌ Спам выключен.", ephemeral=True)
        return
    if count > 20:
        await interaction.response.send_message("❌ Максимум 20.", ephemeral=True)
        return
    log("SPAM", interaction.user, f"-> {user} x{count}")
    await interaction.response.send_message(f"📨 Спамлю {user.mention} в ЛС...", ephemeral=True)
    try:
        for _ in range(count):
            await user.send("👋")
    except discord.Forbidden:
        await interaction.followup.send("❌ Не могу отправить ЛС — у пользователя закрыты ДМ.", ephemeral=True)

@bot.tree.command(name="kick", description="Кикнуть пользователя (Owner/Moder)")
@app_commands.describe(user="Кого кикнуть", reason="Причина")
@is_owner_or_moder()
async def kick(interaction: discord.Interaction, user: discord.Member, reason: str = "Не указана"):
    await user.kick(reason=reason)
    log("KICK", interaction.user, f"-> {user} | {reason}")
    await interaction.response.send_message(f"✅ {user.mention} кикнут. Причина: {reason}")

@bot.tree.command(name="ban", description="Забанить пользователя (только Owner)")
@app_commands.describe(user="Кого банить", reason="Причина")
@is_owner()
async def ban(interaction: discord.Interaction, user: discord.Member, reason: str = "Не указана"):
    await user.ban(reason=reason)
    log("BAN", interaction.user, f"-> {user} | {reason}")
    await interaction.response.send_message(f"✅ {user.mention} забанен. Причина: {reason}")

@bot.tree.command(name="mute", description="Замутить пользователя (Owner/Moder/Helper)")
@app_commands.describe(user="Кого мутить")
@is_owner_moder_or_helper()
async def mute(interaction: discord.Interaction, user: discord.Member):
    muted_role = discord.utils.get(interaction.guild.roles, name="Muted")
    if not muted_role:
        muted_role = await interaction.guild.create_role(name="Muted")
        for channel in interaction.guild.channels:
            await channel.set_permissions(muted_role, send_messages=False, speak=False)
    await user.add_roles(muted_role)
    log("MUTE", interaction.user, f"-> {user}")
    await interaction.response.send_message(f"🔇 {user.mention} замучен.")

@bot.tree.command(name="unmute", description="Размутить пользователя (Owner/Moder)")
@app_commands.describe(user="Кого размутить")
@is_owner_or_moder()
async def unmute(interaction: discord.Interaction, user: discord.Member):
    muted_role = discord.utils.get(interaction.guild.roles, name="Muted")
    if muted_role:
        await user.remove_roles(muted_role)
    log("UNMUTE", interaction.user, f"-> {user}")
    await interaction.response.send_message(f"🔊 {user.mention} размучен.")

@bot.tree.command(name="purge", description="Удалить сообщения в канале (только Owner)")
@app_commands.describe(count="Сколько сообщений удалить (макс 100)")
@is_owner()
async def purge(interaction: discord.Interaction, count: int):
    if count > 100:
        await interaction.response.send_message("❌ Максимум 100.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=count)
    log("PURGE", interaction.user, f"{len(deleted)} сообщений")
    await interaction.followup.send(f"✅ Удалено {len(deleted)} сообщений.", ephemeral=True)

@bot.tree.command(name="info", description="Информация о сервере")
async def info(interaction: discord.Interaction):
    guild = interaction.guild
    embed = discord.Embed(title=guild.name, color=0x2b2d31)
    embed.add_field(name="👥 Участников", value=guild.member_count, inline=True)
    embed.add_field(name="📅 Создан", value=guild.created_at.strftime("%d.%m.%Y"), inline=True)
    embed.add_field(name="👑 Владелец", value=str(guild.owner), inline=True)
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="avatar", description="Показать аватар пользователя")
@app_commands.describe(user="Чей аватар показать")
async def avatar(interaction: discord.Interaction, user: discord.Member = None):
    target = user or interaction.user
    embed = discord.Embed(title=f"Аватар {target.display_name}", color=0x2b2d31)
    embed.set_image(url=target.display_avatar.url)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="help", description="Список всех команд")
async def help_cmd(interaction: discord.Interaction):
    embed = discord.Embed(title="📖 Команды бота", color=0x5865F2)
    embed.add_field(name="🤖 AI", value="`/gpt` — задать вопрос\n`/clear_history` — сбросить диалог", inline=False)
    embed.add_field(name="ℹ️ Инфо", value="`/info` — инфо о сервере\n`/avatar` — аватар юзера", inline=False)
    embed.add_field(name="🎵 Музыка", value="`/play` `/queue` `/shuffle` `/next` `/back`\n`/pause` `/resume` `/clear` `/jump` `/remove`\n`/song` `/lyrics` `/disconnect`", inline=False)
    embed.add_field(name="🟢 Helper + Moder + Owner", value="`/mute` — замутить", inline=False)
    embed.add_field(name="🛡️ Moder + Owner", value="`/kick` — кикнуть\n`/unmute` — размутить", inline=False)
    embed.add_field(name="👑 Только Owner", value="`/panel` — управление ботом\n`/spam` — спам юзера\n`/ban` — забанить\n`/purge` — удалить сообщения", inline=False)
    await interaction.response.send_message(embed=embed)

# ───────────────────────────────────────────
# Музыка
# ───────────────────────────────────────────
import yt_dlp
import asyncio
import random
import string
import io
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# Очереди и состояния по серверам
queues = {}       # guild_id -> list of tracks
current = {}      # guild_id -> current track
history_music = {}  # guild_id -> list of played tracks

YTDL_OPTIONS = {
    'format': 'bestaudio/best',
    'noplaylist': False,
    'quiet': True,
    'default_search': 'ytsearch',
    'source_address': '0.0.0.0',
}

FFMPEG_OPTIONS = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn',
}

async def get_track_info(query: str):
    """Получить информацию о треке через yt-dlp"""
    loop = asyncio.get_event_loop()
    with yt_dlp.YoutubeDL(YTDL_OPTIONS) as ydl:
        try:
            info = await loop.run_in_executor(None, lambda: ydl.extract_info(query, download=False))
            if 'entries' in info:
                info = info['entries'][0]
            return {
                'url': info['url'],
                'title': info.get('title', 'Неизвестно'),
                'duration': info.get('duration', 0),
                'webpage_url': info.get('webpage_url', ''),
                'thumbnail': info.get('thumbnail', ''),
                'uploader': info.get('uploader', 'Неизвестно'),
            }
        except Exception as e:
            return None

def play_next(guild_id, voice_client):
    """Воспроизвести следующий трек"""
    if guild_id not in queues or not queues[guild_id]:
        current.pop(guild_id, None)
        return

    track = queues[guild_id].pop(0)
    current[guild_id] = track

    if guild_id not in history_music:
        history_music[guild_id] = []
    history_music[guild_id].append(track)

    source = discord.FFmpegPCMAudio(track['url'], **FFMPEG_OPTIONS)
    voice_client.play(source, after=lambda e: play_next(guild_id, voice_client))

@bot.tree.command(name="play", description="Воспроизвести трек по ссылке или названию")
@app_commands.describe(query="Ссылка или название трека")
async def play(interaction: discord.Interaction, query: str = None):
    if not interaction.user.voice:
        await interaction.response.send_message("❌ Зайди в голосовой канал!", ephemeral=True)
        return

    await interaction.response.defer()

    vc = interaction.guild.voice_client
    if not vc:
        vc = await interaction.user.voice.channel.connect()

    # Если прикреплён файл
    if query is None:
        await interaction.followup.send("❌ Укажи ссылку или название трека. Пример: `/play Imagine Dragons`")
        return

    track = await get_track_info(query)
    if not track:
        await interaction.followup.send("❌ Не удалось найти трек.")
        return

    guild_id = interaction.guild_id
    if guild_id not in queues:
        queues[guild_id] = []

    if not vc.is_playing():
        current[guild_id] = track
        if guild_id not in history_music:
            history_music[guild_id] = []
        history_music[guild_id].append(track)
        source = discord.FFmpegPCMAudio(track['url'], **FFMPEG_OPTIONS)
        vc.play(source, after=lambda e: play_next(guild_id, vc))
        embed = discord.Embed(title="▶️ Играет", description=f"[{track['title']}]({track['webpage_url']})", color=0x1DB954)
        embed.set_thumbnail(url=track['thumbnail'])
        await interaction.followup.send(embed=embed)
    else:
        queues[guild_id].append(track)
        embed = discord.Embed(title="➕ Добавлено в очередь", description=f"[{track['title']}]({track['webpage_url']})", color=0x5865F2)
        embed.add_field(name="Позиция", value=str(len(queues[guild_id])))
        await interaction.followup.send(embed=embed)

@bot.tree.command(name="queue", description="Список треков в очереди")
async def queue_cmd(interaction: discord.Interaction):
    guild_id = interaction.guild_id
    q = queues.get(guild_id, [])
    cur = current.get(guild_id)

    embed = discord.Embed(title="🎵 Очередь", color=0x5865F2)
    if cur:
        embed.add_field(name="▶️ Сейчас играет", value=f"[{cur['title']}]({cur['webpage_url']})", inline=False)
    if q:
        tracks = "\n".join([f"`{i+1}.` {t['title']}" for i, t in enumerate(q[:10])])
        embed.add_field(name="📋 Очередь", value=tracks, inline=False)
        if len(q) > 10:
            embed.set_footer(text=f"И ещё {len(q)-10} треков...")
    else:
        embed.description = "Очередь пуста"
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="shuffle", description="Перемешать очередь")
async def shuffle(interaction: discord.Interaction):
    guild_id = interaction.guild_id
    q = queues.get(guild_id, [])
    if not q:
        await interaction.response.send_message("❌ Очередь пуста.", ephemeral=True)
        return
    import random
    random.shuffle(queues[guild_id])
    await interaction.response.send_message("🔀 Очередь перемешана!")

@bot.tree.command(name="next", description="Следующий трек")
async def next_track(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if not vc or not vc.is_playing():
        await interaction.response.send_message("❌ Ничего не играет.", ephemeral=True)
        return
    vc.stop()
    await interaction.response.send_message("⏭️ Следующий трек!")

@bot.tree.command(name="back", description="Предыдущий трек")
async def back_track(interaction: discord.Interaction):
    guild_id = interaction.guild_id
    hist = history_music.get(guild_id, [])
    if len(hist) < 2:
        await interaction.response.send_message("❌ Нет предыдущего трека.", ephemeral=True)
        return

    vc = interaction.guild.voice_client
    if not vc:
        await interaction.response.send_message("❌ Бот не в канале.", ephemeral=True)
        return

    prev = hist[-2]
    if guild_id not in queues:
        queues[guild_id] = []
    queues[guild_id].insert(0, prev)
    vc.stop()
    await interaction.response.send_message(f"⏮️ Возвращаюсь к: **{prev['title']}**")

@bot.tree.command(name="pause", description="Поставить на паузу")
async def pause(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_playing():
        vc.pause()
        await interaction.response.send_message("⏸️ Пауза.")
    else:
        await interaction.response.send_message("❌ Ничего не играет.", ephemeral=True)

@bot.tree.command(name="resume", description="Возобновить воспроизведение")
async def resume(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_paused():
        vc.resume()
        await interaction.response.send_message("▶️ Продолжаю!")
    else:
        await interaction.response.send_message("❌ Музыка не на паузе.", ephemeral=True)

@bot.tree.command(name="clear", description="Очистить очередь")
async def clear_queue(interaction: discord.Interaction):
    guild_id = interaction.guild_id
    queues[guild_id] = []
    await interaction.response.send_message("🗑️ Очередь очищена.")

@bot.tree.command(name="jump", description="Перейти к треку по позиции или названию")
@app_commands.describe(position="Номер или название трека")
async def jump(interaction: discord.Interaction, position: str):
    guild_id = interaction.guild_id
    q = queues.get(guild_id, [])
    if not q:
        await interaction.response.send_message("❌ Очередь пуста.", ephemeral=True)
        return

    idx = None
    if position.isdigit():
        idx = int(position) - 1
    else:
        for i, t in enumerate(q):
            if position.lower() in t['title'].lower():
                idx = i
                break

    if idx is None or idx >= len(q):
        await interaction.response.send_message("❌ Трек не найден.", ephemeral=True)
        return

    track = q.pop(idx)
    queues[guild_id].insert(0, track)
    vc = interaction.guild.voice_client
    if vc:
        vc.stop()
    await interaction.response.send_message(f"⏩ Перехожу к: **{track['title']}**")

@bot.tree.command(name="remove", description="Убрать трек из очереди")
@app_commands.describe(position="Номер или название трека")
async def remove(interaction: discord.Interaction, position: str):
    guild_id = interaction.guild_id
    q = queues.get(guild_id, [])
    if not q:
        await interaction.response.send_message("❌ Очередь пуста.", ephemeral=True)
        return

    idx = None
    if position.isdigit():
        idx = int(position) - 1
    else:
        for i, t in enumerate(q):
            if position.lower() in t['title'].lower():
                idx = i
                break

    if idx is None or idx >= len(q):
        await interaction.response.send_message("❌ Трек не найден.", ephemeral=True)
        return

    removed = queues[guild_id].pop(idx)
    await interaction.response.send_message(f"🗑️ Удалён: **{removed['title']}**")

@bot.tree.command(name="song", description="Информация о текущем треке")
async def song(interaction: discord.Interaction):
    guild_id = interaction.guild_id
    cur = current.get(guild_id)
    if not cur:
        await interaction.response.send_message("❌ Ничего не играет.", ephemeral=True)
        return

    mins, secs = divmod(cur.get('duration', 0), 60)
    embed = discord.Embed(title="🎵 Сейчас играет", description=f"[{cur['title']}]({cur['webpage_url']})", color=0x1DB954)
    embed.add_field(name="Исполнитель", value=cur.get('uploader', 'Неизвестно'), inline=True)
    embed.add_field(name="Длительность", value=f"{mins}:{secs:02d}", inline=True)
    embed.set_thumbnail(url=cur.get('thumbnail', ''))
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="lyrics", description="Текст текущей песни")
async def lyrics(interaction: discord.Interaction):
    guild_id = interaction.guild_id
    cur = current.get(guild_id)
    if not cur:
        await interaction.response.send_message("❌ Ничего не играет.", ephemeral=True)
        return
    await interaction.response.send_message(f"🎤 Текст песни для **{cur['title']}**:\nИспользуй [genius.com](https://genius.com/search?q={cur['title'].replace(' ', '+')}) для поиска текста.")

@bot.tree.command(name="disconnect", description="Выкинуть бота из голосового канала")
async def disconnect(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc:
        guild_id = interaction.guild_id
        queues.pop(guild_id, None)
        current.pop(guild_id, None)
        await vc.disconnect()
        await interaction.response.send_message("👋 Отключился от канала.")
    else:
        await interaction.response.send_message("❌ Бот не в канале.", ephemeral=True)

bot.run(DISCORD_TOKEN)
