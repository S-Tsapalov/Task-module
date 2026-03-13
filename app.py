from flask import Flask, render_template, jsonify, request, send_from_directory
from datetime import datetime, timedelta
import json
import os
import shutil
from functools import wraps

app = Flask(__name__)

# Конфигурация
TASKS_FILE = 'tasks.json'
BACKUP_DIR = 'backups'

# Создаем папку для бэкапов если её нет
os.makedirs(BACKUP_DIR, exist_ok=True)

# ========== ФУНКЦИИ ДЛЯ РАБОТЫ С ФАЙЛАМИ ==========

def load_tasks():
    """Загрузить задачи из JSON файла"""
    if not os.path.exists(TASKS_FILE):
        # Создаем файл с начальной структурой
        initial_data = {
            'tasks': [],
            'meta': {
                'last_id': 0,
                'version': '1.0',
                'updated_at': datetime.now().isoformat()
            }
        }
        save_tasks(initial_data)
        return initial_data
    
    with open(TASKS_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_tasks(data):
    """Сохранить задачи в JSON файл с бэкапом"""
    # Обновляем метаданные
    data['meta']['updated_at'] = datetime.now().isoformat()
    
    # Создаем бэкап
    backup_file = os.path.join(
        BACKUP_DIR, 
        f"tasks_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    
    if os.path.exists(TASKS_FILE):
        shutil.copy2(TASKS_FILE, backup_file)
    
    # Удаляем старые бэкапы (оставляем 10 последних)
    backups = sorted([
        f for f in os.listdir(BACKUP_DIR) 
        if f.startswith('tasks_backup_')
    ])
    
    while len(backups) > 10:
        os.remove(os.path.join(BACKUP_DIR, backups.pop(0)))
    
    # Сохраняем новые данные
    with open(TASKS_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_active_tasks():
    """Получить все активные задачи"""
    data = load_tasks()
    return [task for task in data['tasks'] if not task.get('is_deleted', False)]

def get_task_by_id(task_id):
    """Получить задачу по ID"""
    data = load_tasks()
    for task in data['tasks']:
        if task['id'] == task_id and not task.get('is_deleted', False):
            return task
    return None

def create_task(task_data):
    """Создать новую задачу"""
    data = load_tasks()
    
    # Увеличиваем last_id
    data['meta']['last_id'] += 1
    
    new_task = {
        'id': data['meta']['last_id'],
        'description': task_data['description'],
        'start_time': task_data['start_time'],
        'end_time': task_data['end_time'],
        'priority': task_data.get('priority', 'normal'),
        'transfers': int(task_data.get('transfers', 0)),
        'status': task_data.get('status', 'pending'),
        'created_at': datetime.now().isoformat(),
        'updated_at': None,
        'is_deleted': False
    }
    
    data['tasks'].append(new_task)
    save_tasks(data)
    
    return new_task

def update_task(task_id, task_data):
    """Обновить задачу"""
    data = load_tasks()
    
    for task in data['tasks']:
        if task['id'] == task_id and not task.get('is_deleted', False):
            # Обновляем поля
            if 'description' in task_data:
                task['description'] = task_data['description']
            if 'start_time' in task_data:
                task['start_time'] = task_data['start_time']
            if 'end_time' in task_data:
                task['end_time'] = task_data['end_time']
            if 'priority' in task_data:
                task['priority'] = task_data['priority']
            if 'transfers' in task_data:
                task['transfers'] = int(task_data['transfers'])
            if 'status' in task_data:
                task['status'] = task_data['status']
            
            task['updated_at'] = datetime.now().isoformat()
            save_tasks(data)
            return task
    
    return None

def delete_task(task_id):
    """Мягкое удаление задачи"""
    data = load_tasks()
    
    for task in data['tasks']:
        if task['id'] == task_id:
            task['is_deleted'] = True
            task['updated_at'] = datetime.now().isoformat()
            save_tasks(data)
            return True
    
    return False

def transfer_task(task_id):
    """Перенести задачу на следующий день"""
    data = load_tasks()
    
    for task in data['tasks']:
        if task['id'] == task_id and not task.get('is_deleted', False):
            # Парсим время
            start = datetime.fromisoformat(task['start_time'])
            end = datetime.fromisoformat(task['end_time'])
            
            # Переносим на день вперед
            task['start_time'] = (start + timedelta(days=1)).isoformat()
            task['end_time'] = (end + timedelta(days=1)).isoformat()
            task['transfers'] = task.get('transfers', 0) + 1
            task['status'] = 'pending'
            task['updated_at'] = datetime.now().isoformat()
            
            save_tasks(data)
            return task
    
    return None

# ========== ФУНКЦИИ РАСЧЕТА СРОЧНОСТИ ==========

def calculate_time_urgency(start_time, end_time):
    """Рассчитать срочность на основе времени"""
    now = datetime.now()
    start = datetime.fromisoformat(start_time)
    end = datetime.fromisoformat(end_time)
    
    total_duration = (end - start).total_seconds()
    time_passed = (now - start).total_seconds()
    
    if time_passed < 0:
        return 0
    elif time_passed > total_duration:
        return 100
    
    urgency = (time_passed / total_duration) * 100
    return min(max(urgency, 0), 100)

def calculate_priority_urgency(priority):
    """Рассчитать срочность на основе приоритета"""
    weights = {
        'low': 10,
        'normal': 30,
        'high': 60,
        'critical': 90
    }
    return weights.get(priority, 30)

def calculate_transfer_urgency(transfers):
    """Рассчитать срочность на основе переносов"""
    transfers = int(transfers)
    if transfers == 0:
        return 0
    elif transfers <= 2:
        return transfers * 15
    else:
        return 50 + (transfers - 2) * 5

def calculate_status_urgency(status):
    """Рассчитать срочность на основе статуса"""
    weights = {
        'completed': 0,
        'in_progress': 50,
        'pending': 70,
        'overdue': 100
    }
    return weights.get(status, 50)

def calculate_total_urgency(task):
    """Рассчитать общую срочность задачи"""
    weights = {
        'time': 0.4,
        'priority': 0.3,
        'transfers': 0.2,
        'status': 0.1
    }
    
    time_urgency = calculate_time_urgency(task['start_time'], task['end_time'])
    priority_urgency = calculate_priority_urgency(task.get('priority', 'normal'))
    transfer_urgency = calculate_transfer_urgency(task.get('transfers', 0))
    status_urgency = calculate_status_urgency(task.get('status', 'pending'))
    
    total = (
        weights['time'] * time_urgency +
        weights['priority'] * priority_urgency +
        weights['transfers'] * transfer_urgency +
        weights['status'] * status_urgency
    )
    
    return round(total, 2)

def enhance_task_with_urgency(task):
    """Обогатить задачу данными о срочности"""
    enhanced = task.copy()
    
    # Основные метрики
    enhanced['urgency_total'] = calculate_total_urgency(task)
    
    # Определяем уровень срочности
    if enhanced['urgency_total'] >= 80:
        enhanced['urgency_level'] = 'critical'
    elif enhanced['urgency_total'] >= 60:
        enhanced['urgency_level'] = 'high'
    elif enhanced['urgency_total'] >= 40:
        enhanced['urgency_level'] = 'medium'
    elif enhanced['urgency_total'] >= 20:
        enhanced['urgency_level'] = 'low'
    else:
        enhanced['urgency_level'] = 'very_low'
    
    # Компоненты срочности
    enhanced['urgency_components'] = {
        'time': round(calculate_time_urgency(task['start_time'], task['end_time']), 2),
        'priority': round(calculate_priority_urgency(task.get('priority', 'normal')), 2),
        'transfers': round(calculate_transfer_urgency(task.get('transfers', 0)), 2),
        'status': round(calculate_status_urgency(task.get('status', 'pending')), 2)
    }
    
    # Оставшееся время в часах
    end = datetime.fromisoformat(task['end_time'])
    now = datetime.now()
    enhanced['time_remaining'] = max(0, (end - now).total_seconds() / 3600)
    
    return enhanced

# ========== МАРШРУТЫ ДЛЯ ВЕБ-ИНТЕРФЕЙСА ==========

@app.route('/')
def index():
    """Главная страница с виджетом задач"""
    return render_template('index.html')

@app.route('/tasks')
def tasks_page():
    """Страница со всеми задачами"""
    return render_template('tasks.html')

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Обслуживание статических файлов"""
    return send_from_directory('static', filename)

# ========== API МАРШРУТЫ ==========

@app.route('/api/tasks', methods=['GET'])
def api_get_tasks():
    """API: Получить все задачи"""
    tasks = get_active_tasks()
    
    # Обогащаем задачи данными о срочности
    enhanced_tasks = [enhance_task_with_urgency(task) for task in tasks]
    
    # Сортировка
    sort_by = request.args.get('sort_by', 'urgency')
    sort_order = request.args.get('sort_order', 'desc')
    
    if sort_by == 'urgency':
        enhanced_tasks.sort(
            key=lambda x: x['urgency_total'],
            reverse=(sort_order == 'desc')
        )
    elif sort_by == 'start_time':
        enhanced_tasks.sort(
            key=lambda x: x['start_time'],
            reverse=(sort_order == 'desc')
        )
    
    return jsonify(enhanced_tasks)

@app.route('/api/tasks/urgent', methods=['GET'])
def api_get_urgent_tasks():
    """API: Получить срочные задачи"""
    threshold = float(request.args.get('threshold', 70))
    tasks = get_active_tasks()
    
    urgent_tasks = []
    for task in tasks:
        urgency = calculate_total_urgency(task)
        if urgency >= threshold:
            urgent_tasks.append(enhance_task_with_urgency(task))
    
    # Сортируем по срочности
    urgent_tasks.sort(key=lambda x: x['urgency_total'], reverse=True)
    
    return jsonify({
        'tasks': urgent_tasks,
        'count': len(urgent_tasks),
        'threshold': threshold
    })

@app.route('/api/tasks/today', methods=['GET'])
def api_get_today_tasks():
    """API: Получить задачи на сегодня"""
    today = datetime.now().date()
    tasks = get_active_tasks()
    
    today_tasks = []
    for task in tasks:
        task_date = datetime.fromisoformat(task['start_time']).date()
        if task_date == today:
            today_tasks.append(enhance_task_with_urgency(task))
    
    return jsonify(today_tasks)

@app.route('/api/tasks/<int:task_id>', methods=['GET'])
def api_get_task(task_id):
    """API: Получить задачу по ID"""
    task = get_task_by_id(task_id)
    if task:
        return jsonify(enhance_task_with_urgency(task))
    return jsonify({'error': 'Task not found'}), 404

@app.route('/api/tasks', methods=['POST'])
def api_create_task():
    """API: Создать задачу"""
    data = request.get_json()
    
    # Валидация
    if not data.get('description'):
        return jsonify({'error': 'Description is required'}), 400
    
    task = create_task(data)
    return jsonify(enhance_task_with_urgency(task)), 201

@app.route('/api/tasks/<int:task_id>', methods=['PUT'])
def api_update_task(task_id):
    """API: Обновить задачу"""
    data = request.get_json()
    task = update_task(task_id, data)
    
    if task:
        return jsonify(enhance_task_with_urgency(task))
    return jsonify({'error': 'Task not found'}), 404

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
def api_delete_task(task_id):
    """API: Удалить задачу"""
    if delete_task(task_id):
        return jsonify({'success': True})
    return jsonify({'error': 'Task not found'}), 404

@app.route('/api/tasks/<int:task_id>/transfer', methods=['POST'])
def api_transfer_task(task_id):
    """API: Перенести задачу"""
    task = transfer_task(task_id)
    if task:
        return jsonify(enhance_task_with_urgency(task))
    return jsonify({'error': 'Task not found'}), 404

@app.route('/api/tasks/<int:task_id>/complete', methods=['POST'])
def api_complete_task(task_id):
    """API: Отметить задачу как выполненную"""
    task = update_task(task_id, {'status': 'completed'})
    if task:
        return jsonify(enhance_task_with_urgency(task))
    return jsonify({'error': 'Task not found'}), 404

@app.route('/api/stats', methods=['GET'])
def api_get_stats():
    """API: Получить статистику"""
    tasks = get_active_tasks()
    today = datetime.now().date()
    
    stats = {
        'total_tasks': len(tasks),
        'today_tasks': sum(
            1 for t in tasks 
            if datetime.fromisoformat(t['start_time']).date() == today
        ),
        'total_transfers': sum(t.get('transfers', 0) for t in tasks),
        'completed_tasks': sum(1 for t in tasks if t.get('status') == 'completed'),
        'urgent_tasks': sum(
            1 for t in tasks 
            if calculate_total_urgency(t) >= 70
        )
    }
    
    return jsonify(stats)

@app.route('/api/search', methods=['GET'])
def api_search_tasks():
    """API: Поиск задач"""
    query = request.args.get('q', '').lower()
    status = request.args.get('status')
    priority = request.args.get('priority')
    
    tasks = get_active_tasks()
    results = []
    
    for task in tasks:
        match = True
        
        if query and query not in task['description'].lower():
            match = False
        
        if status and task.get('status') != status:
            match = False
        
        if priority and task.get('priority') != priority:
            match = False
        
        if match:
            results.append(enhance_task_with_urgency(task))
    
    return jsonify(results)

# ========== ЗАПУСК ПРИЛОЖЕНИЯ ==========

if __name__ == '__main__':
    print("🚀 Запуск планировщика задач...")
    print(f"📁 Файл с задачами: {TASKS_FILE}")
    print(f"📁 Папка с бэкапами: {BACKUP_DIR}")
    print("=" * 50)
    print("🌐 Главная страница: http://localhost:5000")
    print("📊 API: http://localhost:5000/api/tasks")
    print("=" * 50)
    
    app.run(debug=True, host='0.0.0.0', port=5000)