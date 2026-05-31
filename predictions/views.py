from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from predictions.models import Prediction
from predictions.calculator import recalculate_all


@login_required
def prediction_list(request):
    risk_filter = request.GET.get('risk', '')
    preds = Prediction.objects.filter(subject=None).select_related('student', 'student__group')
    if risk_filter:
        preds = preds.filter(risk_level=risk_filter)
    preds = preds.order_by('risk_level', 'predicted_score')

    all_preds = Prediction.objects.filter(subject=None)
    context = {
        'predictions': preds,
        'risk_filter': risk_filter,
        'total': all_preds.count(),
        'low': all_preds.filter(risk_level='low').count(),
        'medium': all_preds.filter(risk_level='medium').count(),
        'high': all_preds.filter(risk_level='high').count(),
    }
    return render(request, 'predictions/prediction_list.html', context)


@login_required
def run_predictions(request):
    if request.method == 'POST':
        count = recalculate_all()
        messages.success(request, f'Прогнозы пересчитаны: {count} студентов.')
    return redirect('predictions:list')
