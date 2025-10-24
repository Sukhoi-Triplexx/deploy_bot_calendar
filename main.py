import os
import requests
import logging
import asyncio
from datetime import datetime, time
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, JobQueue

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Конфигурация
BOT_TOKEN = "8060853581:AAESUpo1Y6ZR7qC12WLAJkHABSdILuYAnOc"  # Ваш токен

class DeploymentCalendarBot:
    def __init__(self):
        self.api_url = "https://deployhoroscope.ru/api/v1/month"
        self.zodiac_signs = {
            'aries': '♈ Овен',
            'taurus': '♉ Телец', 
            'gemini': '♊ Близнецы',
            'cancer': '♋ Рак',
            'leo': '♌ Лев',
            'virgo': '♍ Дева',
            'libra': '♎ Весы',
            'scorpio': '♏ Скорпион',
            'sagittarius': '♐ Стрелец',
            'capricorn': '♑ Козерог',
            'aquarius': '♒ Водолей',
            'pisces': '♓ Рыбы'
        }
        self.subscribed_users = set()
    
    def get_calendar_data(self, year=None, month=None):
        """Получение реальных данных из API"""
        try:
            if not year or not month:
                now = datetime.now()
                year = now.year
                month = now.month
            
            params = {
                'year': year,
                'month': month
            }
            
            response = requests.get(self.api_url, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            if 'result' in data and 'signs' in data['result']:
                return data
            else:
                logging.error("Неверная структура ответа от API")
                return None
                
        except requests.exceptions.RequestException as e:
            logging.error(f"Ошибка при запросе к API: {e}")
            return None
        except Exception as e:
            logging.error(f"Неожиданная ошибка: {e}")
            return None

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /start"""
        welcome_text = """
🤖 Бот календаря деплоя

Я помогу определить лучшие даты для деплоя в продакшн на основе астрологических данных!

Доступные команды:
/today - Лучшие дни для деплоя сегодня
/sign [знак] - Календарь для вашего знака
/zodiacs - Список всех знаков зодиака
/best_days - Самые благоприятные дни месяца
/daily - Ежедневный отчет
/subscribe - Подписаться на ежедневные уведомления в 8:00
/unsubscribe - Отписаться от уведомлений
/stats - Статистика бота

Легенда:
🟢 - Хороший день для деплоя
🟡 - Нейтральный день  
🔴 - Плохой день для деплоя
        """
        
        keyboard = [
            [InlineKeyboardButton("📅 Сегодня", callback_data="today")],
            [InlineKeyboardButton("♈ Выбрать знак", callback_data="choose_sign")],
            [InlineKeyboardButton("⭐ Лучшие дни", callback_data="best_days")],
            [InlineKeyboardButton("🔔 Подписаться", callback_data="subscribe"),
             InlineKeyboardButton("🔕 Отписаться", callback_data="unsubscribe")],
            [InlineKeyboardButton("❓ Помощь", callback_data="help")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(welcome_text, reply_markup=reply_markup)

    async def today_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать хорошие дни для деплоя сегодня по всем знакам"""
        try:
            today = datetime.now()
            data = self.get_calendar_data(today.year, today.month)
            
            if not data:
                await self.send_message(update, context, "❌ Не удалось получить данные календаря")
                return
            
            # Анализ сегодняшнего дня для всех знаков
            good_signs = []
            neutral_signs = []
            
            for sign_data in data['result']['signs']:
                sign_name = self.zodiac_signs.get(sign_data['id'], sign_data['name_ru'])
                
                if today.day in sign_data['horoscope']['good']:
                    good_signs.append(sign_name)
                elif today.day in sign_data['horoscope']['neutral']:
                    neutral_signs.append(sign_name)
            
            response_text = f"📅 Благоприятные дни для деплоя - {today.day}.{today.month}.{today.year}\n\n"
            
            if good_signs:
                response_text += "🟢 Отличный день для деплоя у:\n" + "\n".join(f"• {sign}" for sign in good_signs)
            elif neutral_signs:
                response_text += "🟡 Нейтральный день для деплоя у:\n" + "\n".join(f"• {sign}" for sign in neutral_signs)
            else:
                response_text += "🔴 Сегодня нет благоприятных дней для деплоя"
                
            await self.send_message(update, context, response_text)
            
        except Exception as e:
            logging.error(f"Ошибка: {e}")
            await self.send_message(update, context, "❌ Произошла ошибка при обработке запроса")

    async def zodiac_signs_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать список всех знаков зодиака"""
        keyboard = []
        row = []
        
        for sign_id, sign_name in self.zodiac_signs.items():
            row.append(InlineKeyboardButton(sign_name, callback_data=f"sign_{sign_id}"))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        
        if row:
            keyboard.append(row)
            
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await self.send_message(update, context, "♈ Выберите ваш знак зодиака:", reply_markup=reply_markup)

    async def sign_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Календарь для конкретного знака зодиака"""
        if not context.args:
            await self.send_message(update, context, "❌ Укажите знак зодиака. Например: /sign овен")
            return
        
        sign_name = context.args[0].lower()
        sign_id = None
        
        # Поиск знака по русскому или английскому названию
        for sid, names in self.zodiac_signs.items():
            if sign_name in sid or sign_name in names.lower():
                sign_id = sid
                break
        
        if not sign_id:
            await self.send_message(update, context, "❌ Знак зодиака не найден. Используйте /zodiacs для списка знаков")
            return
            
        await self.show_sign_calendar(update, context, sign_id)

    async def show_sign_calendar(self, update: Update, context: ContextTypes.DEFAULT_TYPE, sign_id: str):
        """Показать календарь для знака зодиака"""
        today = datetime.now()
        month_data = self.get_calendar_data(today.year, today.month)
        
        if not month_data:
            await self.send_message(update, context, "❌ Не удалось получить данные календаря")
            return
        
        # Поиск данных для выбранного знака
        sign_data = None
        for sign in month_data['result']['signs']:
            if sign['id'] == sign_id:
                sign_data = sign
                break
        
        if not sign_data:
            await self.send_message(update, context, "❌ Данные для знака не найдены")
            return
        
        # Формирование календаря
        sign_name_ru = self.zodiac_signs[sign_id]
        month_name = month_data['result']['month']['name_ru']
        year = month_data['result']['year']
        
        response_text = f"📅 Календарь деплоя для {sign_name_ru}\n"
        response_text += f"Месяц: {month_name} {year}\n\n"
        
        # Хорошие дни
        good_days = sign_data['horoscope']['good']
        response_text += f"🟢 Благоприятные дни ({len(good_days)}): {', '.join(map(str, good_days))}\n\n"
        
        # Нейтральные дни  
        neutral_days = sign_data['horoscope']['neutral']
        response_text += f"🟡 Нейтральные дни ({len(neutral_days)}): {', '.join(map(str, neutral_days))}\n\n"
        
        # Плохие дни
        bad_days = sign_data['horoscope']['bad']
        response_text += f"🔴 Неблагоприятные дни ({len(bad_days)}): {', '.join(map(str, bad_days))}\n\n"
        
        # Рекомендация
        if good_days:
            best_days = ', '.join(map(str, good_days[:3]))
            response_text += f"💡 Рекомендация: Лучше всего деплоить {best_days} {month_name}"
        else:
            response_text += "💡 Рекомендация: В этом месяце нет благоприятных дней для деплоя"
        
        await self.send_message(update, context, response_text)

    async def best_days_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать самые благоприятные дни месяца"""
        today = datetime.now()
        data = self.get_calendar_data(today.year, today.month)
        
        if not data:
            await self.send_message(update, context, "❌ Не удалось получить данные календаря")
            return
        
        # Анализ лучших дней (дни, которые хороши для большинства знаков)
        day_scores = {}
        for sign in data['result']['signs']:
            for day in sign['horoscope']['good']:
                day_scores[day] = day_scores.get(day, 0) + 1
        
        # Сортировка дней по количеству "хороших" оценок
        best_days = sorted(day_scores.items(), key=lambda x: x[1], reverse=True)[:5]
        
        response_text = f"⭐ Топ-5 лучших дней для деплоя в {data['result']['month']['name_ru']}:\n\n"
        
        for day, score in best_days:
            response_text += f"{day} число - благоприятно для {score} из {len(data['result']['signs'])} знаков\n"
        
        response_text += f"\n💡 Эти дни подходят для деплоя большинству команд!"
        
        await self.send_message(update, context, response_text)

    async def subscribe_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Подписка на ежедневные уведомления"""
        user_id = update.effective_user.id
        
        if user_id in self.subscribed_users:
            await self.send_message(update, context, "✅ Вы уже подписаны на ежедневные уведомления!")
        else:
            self.subscribed_users.add(user_id)
            await self.send_message(update, context,
                "🔔 Вы успешно подписались на ежедневные уведомления!\n\n"
                "Каждый день в 8:00 утра вы будете получать информацию о "
                "благоприятных днях для деплоя на сегодня."
            )

    async def unsubscribe_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Отписка от ежедневных уведомлений"""
        user_id = update.effective_user.id
        
        if user_id in self.subscribed_users:
            self.subscribed_users.remove(user_id)
            await self.send_message(update, context, "🔕 Вы отписались от ежедневных уведомлений.")
        else:
            await self.send_message(update, context, "ℹ️ Вы не были подписаны на уведомления.")

    async def daily_summary_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда для ручной проверки ежедневного отчета"""
        today = datetime.now()
        data = self.get_calendar_data(today.year, today.month)
        
        if not data:
            await self.send_message(update, context, "❌ Не удалось получить данные календаря")
            return
        
        # Реальная логика анализа данных из API
        good_signs = []
        neutral_signs = []
        bad_signs = []
        
        for sign_data in data['result']['signs']:
            sign_name = self.zodiac_signs.get(sign_data['id'], sign_data['name_ru'])
            
            if today.day in sign_data['horoscope']['good']:
                good_signs.append(sign_name)
            elif today.day in sign_data['horoscope']['neutral']:
                neutral_signs.append(sign_name)
            elif today.day in sign_data['horoscope']['bad']:
                bad_signs.append(sign_name)
        
        # Формируем детализированный отчет
        message_text = f"📊 Ежедневный отчет на {today.day:02d}.{today.month:02d}.{today.year}\n\n"
        
        message_text += f"Статистика по знакам зодиака:\n"
        message_text += f"🟢 Благоприятно: {len(good_signs)} знаков\n"
        message_text += f"🟡 Нейтрально: {len(neutral_signs)} знаков\n"
        message_text += f"🔴 Неблагоприятно: {len(bad_signs)} знаков\n\n"
        
        # Показываем конкретные знаки для каждого статуса
        if good_signs:
            message_text += f"🟢 Хорошие дни у:\n" + ", ".join(good_signs) + "\n\n"
        
        if neutral_signs:
            message_text += f"🟡 Нейтральные дни у:\n" + ", ".join(neutral_signs) + "\n\n"
        
        if bad_signs:
            message_text += f"🔴 Плохие дни у:\n" + ", ".join(bad_signs) + "\n\n"
        
        # Рекомендация на основе данных
        total_signs = len(data['result']['signs'])
        good_percentage = (len(good_signs) / total_signs) * 100
        
        if good_percentage >= 60:
            recommendation = "💫 Идеальный день для деплоя!"
        elif good_percentage >= 40:
            recommendation = "✅ Хороший день для деплоя"
        elif good_percentage >= 20:
            recommendation = "⚡ Можно деплоить, но будьте осторожны"
        else:
            recommendation = "❌ Лучше перенести деплой"
        
        message_text += f"Рекомендация: {recommendation}"
        
        keyboard = [
            [InlineKeyboardButton("🔔 Подписаться на уведомления", callback_data="subscribe")],
            [InlineKeyboardButton("📅 Лучшие дни месяца", callback_data="best_days")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await self.send_message(update, context, message_text, reply_markup=reply_markup)

    async def stats_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать статистику бота"""
        user_id = update.effective_user.id
        is_subscribed = user_id in self.subscribed_users
        
        stats_text = f"""
📊 Статистика бота:

Подписчики на уведомления: {len(self.subscribed_users)}
Ваш статус: {'🔔 Подписан' if is_subscribed else '🔕 Не подписан'}

Следующая рассылка: завтра в 8:00
        """
        
        keyboard = []
        if is_subscribed:
            keyboard.append([InlineKeyboardButton("🔕 Отписаться", callback_data="unsubscribe")])
        else:
            keyboard.append([InlineKeyboardButton("🔔 Подписаться", callback_data="subscribe")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        await self.send_message(update, context, stats_text, reply_markup=reply_markup)

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать справку"""
        help_text = """
📖 Справка по боту календаря деплоя

Как это работает:
Бот использует астрологические данные для определения благоприятных дней деплоя. Каждый знак зодиака имеет свои "хорошие", "нейтральные" и "плохие" дни.

Основные команды:
/start - Главное меню
/today - Показать благоприятные дни на сегодня
/sign [знак] - Календарь для конкретного знака (например: /sign овен)
/zodiacs - Список всех знаков зодиака
/best_days - Самые благоприятные дни месяца
/daily - Ежедневный отчет
/subscribe - Подписаться на уведомления в 8:00
/unsubscribe - Отписаться от уведомлений
/stats - Статистика бота

Статусы дней:
🟢 Хороший - Идеальное время для деплоя
🟡 Нейтральный - Можно деплоить, но с осторожностью
🔴 Плохой - Лучше избегать деплоя в этот день
        """
        await self.send_message(update, context, help_text)

    async def send_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, reply_markup=None):
        """Универсальный метод отправки сообщений"""
        try:
            if update.message:  # Если это обычное сообщение
                await update.message.reply_text(text, reply_markup=reply_markup)
            elif update.callback_query:  # Если это callback запрос
                await update.callback_query.message.reply_text(text, reply_markup=reply_markup)
            else:
                # Если ничего не подошло, используем context.bot
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=text,
                    reply_markup=reply_markup
                )
        except Exception as e:
            logging.error(f"Ошибка при отправке сообщения: {e}")

    async def send_daily_notifications(self, context: ContextTypes.DEFAULT_TYPE):
        """Ежедневная рассылка уведомлений в 8:00"""
        if not self.subscribed_users:
            logging.info("Нет подписанных пользователей для рассылки")
            return
        
        today = datetime.now()
        data = self.get_calendar_data(today.year, today.month)
        
        if not data:
            logging.error("Не удалось получить данные для ежедневной рассылки")
            return
        
        # Формируем сообщение для рассылки
        message_text = f"🌅 Доброе утро! Календарь деплоя на {today.day:02d}.{today.month:02d}.{today.year}\n\n"
        
        # Реальная логика анализа данных из API
        good_signs = []
        neutral_signs = []
        bad_signs = []
        
        # Анализируем сегодняшний день для всех знаков зодиака
        for sign_data in data['result']['signs']:
            sign_name = self.zodiac_signs.get(sign_data['id'], sign_data['name_ru'])
            
            if today.day in sign_data['horoscope']['good']:
                good_signs.append(sign_name)
            elif today.day in sign_data['horoscope']['neutral']:
                neutral_signs.append(sign_name)
            elif today.day in sign_data['horoscope']['bad']:
                bad_signs.append(sign_name)
        
        # Формируем сообщение на основе реальных данных
        if good_signs:
            message_text += "🟢 Отличный день для деплоя у:\n"
            message_text += "\n".join(f"• {sign}" for sign in good_signs) + "\n\n"
        
        if neutral_signs:
            message_text += "🟡 Нейтральный день для деплоя у:\n"
            message_text += "\n".join(f"• {sign}" for sign in neutral_signs) + "\n\n"
        
        if bad_signs and (not good_signs and not neutral_signs):
            message_text += "🔴 Неблагоприятный день для деплоя у большинства знаков\n\n"
        
        # Добавляем статистику
        total_signs = len(data['result']['signs'])
        message_text += f"Статистика на сегодня:\n"
        message_text += f"🟢 Благоприятно: {len(good_signs)} из {total_signs} знаков\n"
        message_text += f"🟡 Нейтрально: {len(neutral_signs)} из {total_signs} знаков\n"
        message_text += f"🔴 Неблагоприятно: {len(bad_signs)} из {total_signs} знаков\n\n"
        
        # Добавляем рекомендацию
        good_percentage = (len(good_signs) / total_signs) * 100
        if good_percentage >= 50:
            message_text += "💫 Отличный день для деплоя! Большинство знаков имеют благоприятные условия.\n\n"
        elif good_percentage >= 30:
            message_text += "⚡ Неплохой день для деплоя. Есть несколько благоприятных знаков.\n\n"
        else:
            message_text += "💤 Сегодня лучше отдохнуть или провести тестирование.\n\n"
        
        message_text += "💡 Используйте /best_days чтобы увидеть лучшие дни месяца"
        
        # Отправляем сообщения всем подписанным пользователям
        successful_sends = 0
        failed_sends = 0
        
        for user_id in list(self.subscribed_users):
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=message_text
                )
                successful_sends += 1
                await asyncio.sleep(0.1)
            except Exception as e:
                logging.error(f"Не удалось отправить сообщение пользователю {user_id}: {e}")
                failed_sends += 1
                self.subscribed_users.discard(user_id)
        
        logging.info(f"Ежедневная рассылка: успешно {successful_sends}, неудачно {failed_sends}")

    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик callback запросов от кнопок"""
        query = update.callback_query
        await query.answer()
        
        callback_data = query.data
        user_id = query.from_user.id
        
        if callback_data == "today":
            await self.today_command(update, context)
        elif callback_data == "choose_sign":
            await self.zodiac_signs_command(update, context)
        elif callback_data == "best_days":
            await self.best_days_command(update, context)
        elif callback_data == "subscribe":
            if user_id not in self.subscribed_users:
                self.subscribed_users.add(user_id)
                await query.edit_message_text("✅ Вы подписались на ежедневные уведомления!")
            else:
                await query.answer("Вы уже подписаны!", show_alert=True)
        elif callback_data == "unsubscribe":
            if user_id in self.subscribed_users:
                self.subscribed_users.remove(user_id)
                await query.edit_message_text("🔕 Вы отписались от ежедневных уведомлений.")
            else:
                await query.answer("Вы не были подписаны!", show_alert=True)
        elif callback_data == "help":
            await self.help_command(update, context)
        elif callback_data.startswith("sign_"):
            sign_id = callback_data[5:]
            await self.show_sign_calendar(update, context, sign_id)

    def setup_job_queue(self, application: Application):
        """Настройка планировщика заданий"""
        job_queue = application.job_queue
        
        # Ежедневная рассылка в 8:00 утра
        job_queue.run_daily(
            self.send_daily_notifications,
            time(hour=8, minute=0, second=0),
            name="daily_deployment_notifications"
        )
        
        logging.info("Планировщик заданий настроен: ежедневная рассылка в 8:00")

def main():
    """Основная функция запуска бота"""
    application = Application.builder().token(BOT_TOKEN).build()
    
    bot = DeploymentCalendarBot()
    
    # Добавляем обработчики
    application.add_handler(CommandHandler("start", bot.start))
    application.add_handler(CommandHandler("today", bot.today_command))
    application.add_handler(CommandHandler("sign", bot.sign_command))
    application.add_handler(CommandHandler("zodiacs", bot.zodiac_signs_command))
    application.add_handler(CommandHandler("best_days", bot.best_days_command))
    application.add_handler(CommandHandler("daily", bot.daily_summary_command))
    application.add_handler(CommandHandler("subscribe", bot.subscribe_command))
    application.add_handler(CommandHandler("unsubscribe", bot.unsubscribe_command))
    application.add_handler(CommandHandler("stats", bot.stats_command))
    application.add_handler(CommandHandler("help", bot.help_command))
    application.add_handler(CallbackQueryHandler(bot.handle_callback))
    
    # Настраиваем планировщик заданий
    bot.setup_job_queue(application)
    
    # Запускаем бота
    logging.info("Бот запущен!")
    application.run_polling()

if __name__ == "__main__":
    main()