"""
Наполнение базы демонстрационными данными проекта «СтройКонтроль».

Запуск:            python manage.py seed_demo
Повторный запуск:  безопасен — записи обновляются, дубли не создаются.
"""
from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from checkin.models import DailyCheckIn
from drawings.models import Drawing, DrawingMark, DrawingReview
from gamification.models import Badge, WorkerProfile
from projects.models import Comment, Notification, Project, Stage, StatusHistory, Task
from reports.models import DailyReport, Photo, Timesheet, WorkRecord
from users.models import User

PASSWORDS = {
    'smirnova': 'Admin2026!City',
    'petrov': 'ProRab2026!',
    'ivanov': 'Rabochiy2026!',
    'sidorov': 'Rabochiy2026!',
}


class Command(BaseCommand):
    help = 'Создаёт демонстрационные данные: пользователи, проект, этапы, задачи, отчёты, чертежи, отметки.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--skip-files', action='store_true',
            help='Не генерировать файлы фото и чертежа',
        )

    # ------------------------------------------------------------------ helpers
    def ok(self, text):
        self.stdout.write(self.style.SUCCESS(f'  [OK] {text}'))

    def info(self, text):
        self.stdout.write(f'  {text}')

    def make_png(self, size, background, grid=False):
        """Простая картинка-заглушка, чтобы файлы в media были настоящими."""
        img = Image.new('RGB', size, background)
        draw = ImageDraw.Draw(img)
        w, h = size
        if grid:
            for x in range(0, w, 40):
                draw.line([(x, 0), (x, h)], fill=(215, 220, 228), width=1)
            for y in range(0, h, 40):
                draw.line([(0, y), (w, y)], fill=(215, 220, 228), width=1)
            draw.rectangle([60, 60, w - 60, h - 60], outline=(40, 60, 90), width=3)
            draw.line([60, h // 2, w - 60, h // 2], fill=(40, 60, 90), width=2)
            draw.line([w // 2, 60, w // 2, h - 60], fill=(40, 60, 90), width=2)
        else:
            draw.rectangle([0, h - 120, w, h], fill=(90, 100, 110))
            draw.rectangle([80, 120, 300, h - 120], fill=(150, 160, 172))
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        return ContentFile(buffer.getvalue())

    def scene_png(self, kind):
        """Различимые кадры площадки: пустырь, котлован, каркас, готовый контур."""
        width, height = 640, 400
        img = Image.new('RGB', (width, height), (198, 230, 228))
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 250, width, height], fill=(196, 176, 142))
        if kind == 'before':
            draw.polygon([(48, 250), (86, 150), (124, 250)], fill=(46, 125, 92))
            draw.rectangle([70, 188, 82, 250], fill=(120, 86, 48))
            draw.rectangle([150, 210, 520, 248], outline=(122, 98, 64), width=3)
        elif kind == 'pit':
            draw.polygon([(140, 250), (190, 340), (470, 340), (520, 250)], fill=(138, 112, 74))
            draw.rectangle([210, 188, 248, 250], fill=(196, 154, 62))
        elif kind == 'frame':
            draw.rectangle([170, 96, 480, 250], outline=(15, 110, 120), width=8)
            for x in (230, 310, 390):
                draw.line([(x, 96), (x, 250)], fill=(15, 110, 120), width=5)
            for y in (146, 198):
                draw.line([(170, y), (480, y)], fill=(15, 110, 120), width=5)
        else:
            draw.rectangle([160, 78, 490, 250], fill=(236, 248, 248), outline=(15, 110, 120), width=6)
            draw.polygon([(140, 78), (325, 24), (510, 78)], fill=(15, 110, 120))
            for row in (108, 158, 206):
                for col in (190, 260, 330, 410):
                    draw.rectangle([col, row, col + 38, row + 28], fill=(133, 206, 209))
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        return ContentFile(buffer.getvalue())

    def get_user(self, username, role, **extra):
        """Создаёт пользователя или обновляет существующего (пароль не сбрасывает)."""
        user = User.objects.filter(username=username).first()
        if user:
            user.role = role
            for field, value in extra.items():
                setattr(user, field, value)
            user.save()
            self.info(f'= пользователь {username} (обновлён)')
            return user

        user = User.objects.create_user(
            username=username, password=PASSWORDS[username], role=role, **extra
        )
        self.ok(f'пользователь {username} ({user.get_role_display()})')
        return user

    # ------------------------------------------------------------------- handle
    @transaction.atomic
    def handle(self, *args, **options):
        skip_files = options['skip_files']
        today = timezone.localdate()
        self.stdout.write(self.style.MIGRATE_HEADING('Наполнение демо-данными'))

        # --- 1. Пользователи ---------------------------------------------------
        self.stdout.write('Пользователи:')
        customer = self.get_user(
            'smirnova', User.Role.ADMIN,
            first_name='Анна', last_name='Смирнова', email='smirnova@city.local',
            phone='+79001112233', is_moderated=True, is_staff=True,
        )
        contractor = self.get_user(
            'petrov', User.Role.CONTRACTOR,
            first_name='Сергей', last_name='Петров', email='petrov@stroymontazh.local',
            phone='+79001234567', company='ООО «СтройМонтаж»', is_moderated=True,
        )
        worker1 = self.get_user(
            'ivanov', User.Role.WORKER,
            first_name='Иван', last_name='Иванов', phone='+79005556677',
            specialization='Каменщик', employer=contractor,
        )
        worker2 = self.get_user(
            'sidorov', User.Role.WORKER,
            first_name='Пётр', last_name='Сидоров', phone='+79005558899',
            specialization='Арматурщик', employer=contractor,
        )
        foreman = User.objects.filter(is_superuser=True).first() or customer

        # --- 2. Проект ---------------------------------------------------------
        self.stdout.write('Проект и этапы:')
        project, created = Project.objects.update_or_create(
            name='Школа №14',
            defaults=dict(
                address='ул. Ленина, 5, Брянск',
                latitude=53.2528, longitude=34.3712,
                description='Строительство общеобразовательной школы на 825 мест, 3 этажа.',
                status=Project.Status.IN_PROGRESS,
                planned_start_date=today - timedelta(days=100),
                planned_end_date=today + timedelta(days=265),
                budget=Decimal('150000000.00'),
                spent_budget=Decimal('12500000.00'),
                customer=customer, contractor=contractor,
            ),
        )
        self.ok(f'проект «{project.name}»')

        # второй проект — чтобы на карте было больше одной точки
        project2, _ = Project.objects.update_or_create(
            name='Реконструкция набережной',
            defaults=dict(
                address='набережная Десны, участок 2, Брянск',
                latitude=53.2365, longitude=34.3518,
                description='Благоустройство и укрепление береговой линии.',
                status=Project.Status.PLANNING,
                planned_start_date=today + timedelta(days=45),
                planned_end_date=today + timedelta(days=400),
                budget=Decimal('84000000.00'),
                spent_budget=Decimal('0.00'),
                customer=customer, contractor=contractor,
            ),
        )
        self.ok(f'проект «{project2.name}»')

        stages_data = [
            ('Котлован и фундамент', 0, Stage.Status.COMPLETED, 100, 100, -100, -10),
            ('Возведение каркаса', 1, Stage.Status.IN_PROGRESS, 40, 25, -9, 140),
            ('Кровля и фасады', 2, Stage.Status.NOT_STARTED, 0, 0, 141, 265),
        ]
        stages = {}
        for name, order, status, planned, actual, start_offset, end_offset in stages_data:
            stage, _ = Stage.objects.update_or_create(
                project=project, order=order,
                defaults=dict(
                    name=name,
                    description=f'Этап «{name}» по графику производства работ.',
                    status=status,
                    planned_progress=planned, actual_progress=actual,
                    planned_start_date=today + timedelta(days=start_offset),
                    planned_end_date=today + timedelta(days=end_offset),
                    actual_start_date=today + timedelta(days=start_offset) if actual else None,
                    actual_end_date=today + timedelta(days=end_offset) if status == Stage.Status.COMPLETED else None,
                ),
            )
            stages[order] = stage
            self.ok(f'этап {order}: {name} ({actual}%)')

        # --- 3. Задачи ---------------------------------------------------------
        self.stdout.write('Задачи:')
        defect, _ = Task.objects.update_or_create(
            project=project, title='Трещина в стене по оси А-3',
            defaults=dict(
                stage=stages[1],
                description='Обнаружена при осмотре второго этажа, ширина раскрытия 2 мм.',
                task_type=Task.TaskType.DEFECT,
                priority=Task.Priority.HIGH,
                status=Task.Status.IN_PROGRESS,
                assigned_to=worker1, created_by=contractor,
                due_date=today + timedelta(days=6),
            ),
        )
        work_task, _ = Task.objects.update_or_create(
            project=project, title='Кладка перегородок 2 этажа',
            defaults=dict(
                stage=stages[1],
                description='Кладка газобетонных перегородок согласно плану АР-2.',
                task_type=Task.TaskType.WORK,
                priority=Task.Priority.MEDIUM,
                status=Task.Status.IN_PROGRESS,
                assigned_to=worker1, created_by=contractor,
                due_date=today + timedelta(days=20),
            ),
        )
        inspection, _ = Task.objects.update_or_create(
            project=project, title='Приёмка армирования фундамента',
            defaults=dict(
                stage=stages[0],
                description='Проверка соответствия армирования проекту КР-1.',
                task_type=Task.TaskType.INSPECTION,
                priority=Task.Priority.CRITICAL,
                status=Task.Status.CLOSED,
                assigned_to=contractor, created_by=customer,
                due_date=today - timedelta(days=15),
                completed_at=timezone.now() - timedelta(days=14),
            ),
        )
        self.ok(f'задач: {project.tasks.count()}')

        # --- 4. История, уведомления, комментарии ------------------------------
        StatusHistory.objects.get_or_create(
            project=project, field_name='status',
            old_value=Project.Status.PLANNING, new_value=Project.Status.IN_PROGRESS,
            defaults=dict(changed_by=customer, comment='Подписан акт передачи площадки'),
        )
        StatusHistory.objects.get_or_create(
            task=defect, field_name='status',
            old_value=Task.Status.OPEN, new_value=Task.Status.IN_PROGRESS,
            defaults=dict(changed_by=worker1, comment='Принято в работу'),
        )
        Notification.objects.get_or_create(
            user=worker1, notification_type=Notification.NotificationType.TASK_ASSIGNED,
            title='Назначена задача: Трещина в стене по оси А-3',
            defaults=dict(
                message='Прораб назначил вам дефект с высоким приоритетом. Срок — 6 дней.',
                related_project=project, related_task=defect, is_read=False,
            ),
        )
        Notification.objects.get_or_create(
            user=contractor, notification_type=Notification.NotificationType.DEADLINE_APPROACHING,
            title='Приближается срок по задаче',
            defaults=dict(
                message='До срока устранения дефекта осталось менее недели.',
                related_project=project, related_task=defect, is_read=False,
            ),
        )
        Comment.objects.get_or_create(
            task=defect, author=contractor,
            defaults=dict(text='Замеры зафиксированы в журнале. Устранить до приёмки этапа.'),
        )
        Comment.objects.get_or_create(
            project=project, author=customer,
            defaults=dict(text='Прошу ускорить работы по каркасу, отставание 15 пунктов.'),
        )
        self.ok('история, уведомления, комментарии')

        # --- 5. Фото и ежедневный отчёт ----------------------------------------
        self.stdout.write('Отчёты и выработка:')
        photos = []
        if not skip_files:
            project.before_photo.save('school-before.png', self.scene_png('before'), save=True)
            frames = [
                ('Площадка до котлована', 'pit', 80, 'Разработка котлована, вывоз грунта.'),
                ('Каркас 2 этажа, ось А-3', 'frame', 40, 'Монтаж каркаса второго этажа.'),
                (
                    'Общий вид объекта с юга', 'now', 1,
                    'Кладка перегородок 2 этажа — 42 м². Монтаж опалубки колонн.',
                ),
            ]
            for caption, kind, days_ago, works in frames:
                photo = Photo.objects.filter(caption=caption).first()
                if not photo:
                    photo = Photo(caption=caption, uploaded_by=contractor)
                photo.file.save(f'school-{kind}.png', self.scene_png(kind), save=False)
                photo.uploaded_by = contractor
                photo.latitude = 53.2528
                photo.longitude = 34.3712
                photo.save()
                Photo.objects.filter(pk=photo.pk).update(
                    uploaded_at=timezone.now() - timedelta(days=days_ago),
                )
                day = today - timedelta(days=days_ago)
                frame_report, _ = DailyReport.objects.update_or_create(
                    project=project, report_date=day,
                    defaults=dict(
                        weather='Облачно, без осадков',
                        completed_works=works,
                        materials_used='По журналу производства работ.',
                        workers_count=14, reported_by=contractor,
                    ),
                )
                frame_report.photos.add(photo)
                photos.append(photo)
            bank_before = self.scene_png('before')
            project2.before_photo.save('bank-before.png', bank_before, save=True)
            bank_now = Photo.objects.filter(caption='Набережная, текущий вид').first()
            if not bank_now:
                bank_now = Photo(caption='Набережная, текущий вид', uploaded_by=contractor)
            bank_now.file.save('bank-now.png', self.scene_png('now'), save=False)
            bank_now.uploaded_by = contractor
            bank_now.save()
            bank_report, _ = DailyReport.objects.update_or_create(
                project=project2, report_date=today - timedelta(days=3),
                defaults=dict(
                    weather='Ясно',
                    completed_works='Подготовка берегового откоса.',
                    workers_count=6, reported_by=contractor,
                ),
            )
            bank_report.photos.add(bank_now)
            self.ok(f'кадры стройки: {len(photos)}, снимки «до» сохранены')
        else:
            report, _ = DailyReport.objects.update_or_create(
                project=project, report_date=today - timedelta(days=1),
                defaults=dict(
                    weather='Облачно, +4 °C, без осадков',
                    completed_works='Кладка перегородок 2 этажа — 42 м². Монтаж опалубки колонн.',
                    materials_used='Газобетон D500 — 18 паллет, клей — 24 мешка.',
                    problems='Задержка поставки арматуры на 1 день.',
                    plans_tomorrow='Продолжить кладку, начать армирование колонн оси Б.',
                    workers_count=14, reported_by=contractor,
                ),
            )
            self.ok(f'ежедневный отчёт за {report.report_date:%d.%m.%Y}')

        # --- 6. Выработка ------------------------------------------------------
        records = [
            (worker1, 0, 8.0, 'Кладка перегородок', 12.5, 'м²', 5),
            (worker1, 1, 8.0, 'Кладка перегородок', 11.0, 'м²', 4),
            (worker1, 2, 7.5, 'Кладка перегородок', 10.2, 'м²', 4),
            (worker2, 0, 8.0, 'Вязка арматуры', 0.85, 'т', 5),
            (worker2, 1, 9.0, 'Вязка арматуры', 0.92, 'т', 4),
        ]
        for worker, offset, hours, work_type, volume, unit, rating in records:
            WorkRecord.objects.update_or_create(
                worker=worker, project=project, date=today - timedelta(days=offset),
                work_type=work_type,
                defaults=dict(
                    task=work_task if worker == worker1 else None,
                    hours_worked=hours, volume_completed=volume, unit=unit,
                    quality_rating=rating, approved_by=contractor,
                ),
            )
        self.ok(f'записей о выработке: {WorkRecord.objects.filter(project=project).count()}')

        for worker, hours, days, overtime in [(worker1, 168.0, 21, 6.0), (worker2, 176.0, 22, 12.0)]:
            Timesheet.objects.update_or_create(
                worker=worker, month=today.month, year=today.year,
                defaults=dict(
                    total_hours=hours, total_days=days, overtime_hours=overtime,
                    status=Timesheet.Status.SUBMITTED,
                ),
            )
        self.ok(f'табелей за {today.month:02d}/{today.year}: 2')

        # --- 7. Чертежи, отметки, рецензии -------------------------------------
        self.stdout.write('Чертежи:')
        drawing = Drawing.objects.filter(project=project, title='План 2 этажа', version=1).first()
        if not drawing:
            drawing = Drawing(project=project, title='План 2 этажа', version=1)
            if not skip_files:
                drawing.file.save(
                    'demo-plan-2.png',
                    self.make_png((900, 620), (250, 251, 253), grid=True),
                    save=False,
                )
        drawing.uploaded_by = contractor
        drawing.status = Drawing.Status.CURRENT
        drawing.floor = '2'
        drawing.section = Drawing.Section.AR
        drawing.save()

        old_drawing = Drawing.objects.filter(project=project, title='План 2 этажа (ред. 0)').first()
        if not old_drawing:
            old_drawing = Drawing(project=project, title='План 2 этажа (ред. 0)')
            if not skip_files:
                old_drawing.file.save(
                    'demo-plan-2-old.png',
                    self.make_png((900, 620), (245, 245, 245), grid=True),
                    save=False,
                )
        old_drawing.version = 1
        old_drawing.status = Drawing.Status.CANCELLED
        old_drawing.cancelled_at = timezone.now() - timedelta(days=12)
        old_drawing.cancelled_reason = 'Заменён ревизией 1 после корректировки оси А-3.'
        old_drawing.uploaded_by = contractor
        old_drawing.floor = '2'
        old_drawing.section = Drawing.Section.AR
        old_drawing.save()

        DrawingMark.objects.update_or_create(
            drawing=drawing, x_position=32.5, y_position=48.0,
            defaults=dict(task=defect, comment='Трещина по оси А-3, см. задачу', created_by=contractor),
        )
        DrawingMark.objects.update_or_create(
            drawing=drawing, x_position=68.0, y_position=27.5,
            defaults=dict(comment='Уточнить привязку вентиляционной шахты', created_by=customer),
        )
        DrawingReview.objects.update_or_create(
            drawing=drawing, reviewer=customer,
            defaults=dict(rating=4, comment='Замечания по оси А-3, в остальном принято.', has_issues=True),
        )
        self.ok(f'чертежей: {project.drawings.count()}, отметок: {drawing.marks.count()}')

        # --- 8. Достижения и профили -------------------------------------------
        self.stdout.write('Геймификация:')
        badges = {}
        for slug, name, icon, requirement, xp in [
            ('first-hundred', 'Первая сотня', Badge.Icon.TROPHY, 'Набрать 100 XP', 100),
            ('no-defects', 'Работа без дефектов', Badge.Icon.SHIELD, '30 дней без замечаний', 250),
            ('streak-14', 'Две недели подряд', Badge.Icon.FLAME, '14 дней подряд на объекте', 200),
            ('on-time', 'Точно в срок', Badge.Icon.CLOCK, '10 задач, сданных в срок', 150),
        ]:
            badge, _ = Badge.objects.update_or_create(
                name=name,
                defaults=dict(description=f'Достижение «{name}».', icon=icon,
                              requirement=requirement, xp_reward=xp),
            )
            badges[slug] = badge
        self.ok(f'достижений: {Badge.objects.count()}')

        for worker, xp, completed, on_time, reports_count, defects, streak, rating, user_badges in [
            (worker1, 500, 24, 21, 18, 3, 14, 4.6, ['first-hundred', 'streak-14', 'on-time']),
            (worker2, 120, 9, 7, 6, 0, 5, 4.2, ['first-hundred']),
        ]:
            profile, _ = WorkerProfile.objects.get_or_create(user=worker)
            profile.experience_points = xp
            profile.completed_tasks = completed
            profile.on_time_tasks = on_time
            profile.reports_submitted = reports_count
            profile.defects_fixed = defects
            profile.streak_days = streak
            profile.rating = rating
            profile.level = profile.calculate_level()
            profile.save()
            profile.badges.set([badges[slug] for slug in user_badges])
            self.ok(f'профиль {worker.username}: уровень {profile.level}, {xp} XP')

        # --- 9. Отметки о приходе ----------------------------------------------
        self.stdout.write('Отметки о приходе:')
        for worker, hour_in, minute_in, hour_out, valid, confirmed, lat, lng in [
            (worker1, 8, 5, 17, True, True, 55.7559, 37.6174),
            (worker2, 8, 12, 17, True, False, 55.7557, 37.6171),
        ]:
            check_in = timezone.make_aware(datetime.combine(today, datetime.min.time())) + timedelta(
                hours=hour_in, minutes=minute_in
            )
            DailyCheckIn.objects.update_or_create(
                worker=worker, project=project, check_in_time=check_in,
                defaults=dict(
                    check_out_time=check_in + timedelta(hours=hour_out - hour_in, minutes=5),
                    check_in_code='A14007',
                    location_lat=lat, location_lng=lng,
                    is_valid=valid, is_confirmed_by_foreman=confirmed,
                    notes='Отметка через мобильное приложение',
                ),
            )
        # некорректная отметка — вне радиуса объекта, для проверки модерации
        far_check_in = timezone.make_aware(datetime.combine(today, datetime.min.time())) + timedelta(hours=9)
        DailyCheckIn.objects.update_or_create(
            worker=worker2, project=project2, check_in_time=far_check_in,
            defaults=dict(
                check_in_code='A14007', location_lat=55.7000, location_lng=37.5000,
                is_valid=False, is_confirmed_by_foreman=False,
                notes='Отметка вне радиуса объекта, требует проверки прорабом',
            ),
        )
        self.ok(f'отметок о приходе: {DailyCheckIn.objects.count()}')

        # --- Итог --------------------------------------------------------------
        self.stdout.write(self.style.MIGRATE_HEADING('Итого записей по моделям:'))
        models = [
            User, Project, Stage, Task, StatusHistory, Notification, Comment,
            Photo, DailyReport, WorkRecord, Timesheet,
            Drawing, DrawingMark, DrawingReview, Badge, WorkerProfile, DailyCheckIn,
        ]
        for model in models:
            self.stdout.write(f'  {model._meta.verbose_name_plural:<28} {model.objects.count()}')

        self.stdout.write('')
        self.stdout.write(self.style.WARNING('Пароли демо-пользователей (только для разработки):'))
        for username, password in PASSWORDS.items():
            self.stdout.write(f'  {username:<12} {password}')
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('Готово. Открой http://127.0.0.1:8000/admin/'))