# Panel ve özellik denemeleri — 2 Kasım 2026

Bu rapor otomatik testleri gösterir. Ekrandaki düğmelere tek tek basılarak yapılmış bir kabul testi değildir.

Osman (8000), Ömer (8003) ve Duygu (8002) panellerinin sağlık kontrolleri HTTP 200 döndü. Dört panel için uygulamada açma isteği gönderildi; araç bu istekleri kuyruğa aldı.

## Özellik grupları

| Özellik | Test sayısı | Sonuç |
|---|---:|---|
| Giriş, oturum, yetki ve API güvenliği | 6 | Geçti |
| QR doğrulama ve giriş/çıkış jetonu | 6 | Geçti |
| Eşzamanlı işlem ve tutarlı panel verisi | 4 | Geçti |
| Çalışma kuralları ve temel hesaplar | 6 | Geçti |
| 20 eşzamanlı kullanıcı | 1 | Geçti |
| Gelememe ve telafi talepleri | 10 | Geçti |
| Osman ve temsilci yetkileri | 6 | Geçti |
| Telafi devri, zorunlu planlama ve kalan dakika | 9 | Geçti |
| Şifre kuralları | 2 | Geçti |
| Ceza planlama ve QR zorunluluğu | 5 | Geçti |
| Kişisel kurallar | 8 | Geçti |
| Seçim süresi ve ek hak | 6 | Geçti |
| Program öncesi/sonrası karşılaştırma | 5 | Geçti |
| Kendi kaydı, kısmi zamanlı/İŞKUR sınırları | 8 | Geçti |
| Yedek doğrulama, sorun bildirimi ve kurtarma | 9 | Geçti |
| Hata düzeltmeleri ve veri kaydı | 10 | Geçti |
| Haftalık program | 9 | Geçti |
| Onay/red ve isteğe bağlı açıklama | 5 | Geçti |
| Eski kayıt ve fotoğraf aktarımı | 3 | Geçti |
| Normal mesai/ceza planlayıcı | 9 | Geçti |
| Pazartesi teyidi, talepler ve unutulan giriş/çıkış | 6 | Geçti |

133 testin tamamı PostgreSQL üzerinde geçti. 20 eşzamanlı istemcinin 160 isteğinde 0 hata çıktı. Uygulama testleri ayrı test veritabanında çalıştı; mevcut kullanıcı kayıtları ve programlar değiştirilmedi.

Arayüz hesap/yenileme kontrolleri de geçti: ceza/QR zorunluluğu, bildirim sayacı, oturum kapatma yarışı, birleşik planlayıcı, kalan dakika hesabı ve anlık telafi sayacı.

## Bekleyen gerçek ekran denemeleri

Masaüstü kontrol aracı native pipe bağlantısı kuramadı. Alternatif test sunucusu ve tarayıcı denemesini başlatan işlem otomatik onay denetimince blocked by policy gerekçesiyle reddedildi. Bu nedenle görsel düzen, telefonda dokunma/klavye, gerçek kamera izni, fiziksel QR okuma, gerçek fotoğraf yükleme ve bütün ekran akışlarının elle denenmesi tamamlanamadı. Sunucu testinin geçmesi bu maddelerin doğrulandığı anlamına gelmez.

## Tek tek çalıştırılan otomatik senaryolar

### Giriş, oturum, yetki ve API güvenliği

- `test_normalized_models_and_anonymous_access`
- `test_csrf_real_login_and_logout`
- `test_password_change_invalidates_other_sessions`
- `test_login_rate_limit`
- `test_schedule_api_and_double_decision`
- `test_private_photo_real_decode`

### QR doğrulama ve giriş/çıkış jetonu

- `test_qr_account_can_only_see_screen_and_own_identity`
- `test_qr_not_counted_as_worker_and_cannot_be_representative`
- `test_scan_context_then_real_checkin_and_checkout`
- `test_invalid_expired_and_foreign_shift_do_not_create_attendance`
- `test_backup_can_restore_qr_role_but_not_grant_it_management`
- `test_employee_and_representative_scan_endpoint`

### Eşzamanlı işlem ve tutarlı panel verisi

- `test_panel_snapshot_is_consistent_without_blocking_writes`
- `test_same_qr_checkin_cannot_create_two_entries`
- `test_two_managers_cannot_apply_same_penalty_twice`
- `test_two_approvals_cannot_overbook_last_slot`

### Çalışma kuralları ve temel hesaplar

- `test_weekly_targets_and_lunch`
- `test_approval_overlap_and_capacity`
- `test_lateness_first_three_fourth_and_actual_credit`
- `test_long_delay_and_bad_qr`
- `test_monthly_change_reset`
- `test_hierarchy_daily_report_escalation_photo_and_privacy`

### 20 eşzamanlı kullanıcı

- `test_twenty_concurrent_panels_with_thirty_accounts`

### Gelememe ve telafi talepleri

- `test_absence_and_next_week_extra_hours_need_one_manager_approval`
- `test_same_week_and_partial_absence_preserve_remaining_normal_hours`
- `test_invalid_week_duration_source_and_overlap_are_rejected`
- `test_duplicate_submission_and_changed_source_are_rechecked`
- `test_rejection_creates_no_extra_obligation`
- `test_makeup_work_is_credited_separately_and_reduces_extra_balance`
- `test_makeup_cannot_be_created_without_absence_or_cancelled_to_erase_hours`
- `test_attendance_conflict_and_open_entry_are_not_silently_discarded`
- `test_orm_and_backup_preserve_makeup_kind_and_source_link`
- `test_partial_attended_shift_retains_history_and_never_credits_excused_interval`

### Osman ve temsilci yetkileri

- `test_representative_has_full_management_and_keeps_workload`
- `test_representative_approves_and_both_managers_see_history`
- `test_primary_queue_escalation_and_reply`
- `test_assignment_change_revokes_old_privileges`
- `test_one_click_normal_report_still_requires_issue_details`
- `test_both_can_resolve_special_before_escalation_but_not_without_photo`

### Telafi devri, zorunlu planlama ve kalan dakika

- `test_unworked_expired_makeup_is_mandatory_and_cannot_be_omitted`
- `test_already_scheduled_makeup_is_not_added_twice`
- `test_future_makeup_can_be_moved_into_this_weeks_combined_program`
- `test_rejected_transfer_preserves_existing_makeup_booking`
- `test_debt_carries_over_repeatedly_without_growing_or_resetting`
- `test_only_approved_work_reduces_carried_debt`
- `test_approval_rechecks_new_unplanned_debt`
- `test_residual_minutes_can_be_planned_exactly_without_changing_normal_step`
- `test_minute_precision_cannot_be_used_to_fragment_normal_work`

### Şifre kuralları

- `test_short_numeric_password_allowed_but_empty_rejected`
- `test_short_password_logs_in_and_auth_stays_required`

### Ceza planlama ve QR zorunluluğu

- `test_unplanned_debt_blocks_new_entry_and_scan`
- `test_planned_debt_requires_one_use_qr_context_even_when_global_qr_disabled`
- `test_qr_context_expires_and_does_not_transfer_to_other_session`
- `test_past_cancelled_or_pending_penalty_choices_do_not_unlock_entry`
- `test_notification_receipts_are_private_and_later_notices_remain_unread`

### Kişisel kurallar

- `test_overrides_affect_only_selected_person_and_are_private`
- `test_both_managers_can_edit_and_employee_cannot`
- `test_personal_minimum_days_and_target_checked_at_approval`
- `test_personal_delay_limit_and_both_penalty_amounts`
- `test_reset_returns_to_live_global_defaults`
- `test_invalid_values_and_admin_target_rejected`
- `test_personal_rules_survive_orm_roundtrip`
- `test_iskur_weekly_limit_is_enforced_for_managers_and_old_overrides`

### Seçim süresi ve ek hak

- `test_change_allowance_does_not_silently_disable_deadline`
- `test_both_managers_can_open_only_selected_person_and_week`
- `test_extension_expires_and_can_be_revoked`
- `test_grant_does_not_bypass_hours_capacity_or_manager_approval`
- `test_permissions_and_invalid_expirations`
- `test_persistence_and_privacy`

### Program öncesi/sonrası karşılaştırma

- `test_first_program_has_empty_before_and_full_after`
- `test_changed_program_keeps_before_even_after_old_shifts_cancel`
- `test_client_cannot_forge_before_snapshot`
- `test_old_request_gains_snapshot_when_approved`
- `test_report_can_be_rejected_without_note_and_worker_cannot_decide`

### Kendi kaydı, kısmi zamanlı/İŞKUR sınırları

- `test_part_time_registration_logs_in_immediately_and_has_no_privileges`
- `test_iskur_default_and_custom_hours_are_persistent`
- `test_duplicate_username_case_and_existing_account_are_preserved`
- `test_invalid_fields_and_hour_limits_do_not_create_accounts`
- `test_registration_rate_limit`
- `test_registration_requires_csrf_and_bootstrapped_admin`
- `test_logged_in_account_cannot_register_another_user`
- `test_one_penalty_amount_for_both_delay_conditions`

### Yedek doğrulama, sorun bildirimi ve kurtarma

- `test_history_reconciles_credits_and_appeal_without_exposing_other_people`
- `test_operational_notice_is_deduplicated_and_recovery_is_visible`
- `test_prepare_live_flags_only_demo_passwords`
- `test_server_exposes_exceptional_weekly_targets`
- `test_backup_checksum_rejects_tampering`
- `test_monitor_emits_one_problem_and_one_recovery`
- `test_changed_operational_problem_is_not_suppressed`
- `test_failed_notice_does_not_advance_monitor_state`
- `test_invalid_manifest_is_reported_as_command_error`

### Hata düzeltmeleri ve veri kaydı

- `test_unchanged_poll_does_not_read_history_or_take_write_lock`
- `test_poll_refreshes_on_change_week_minute_and_user`
- `test_unchanged_token_never_bypasses_session_revocation`
- `test_temporary_password_blocks_early_action_branches`
- `test_malformed_requests_return_errors_without_writes`
- `test_body_size_limit_returns_json`
- `test_private_and_management_routes_do_not_accept_worker`
- `test_inactive_employee_request_can_only_be_rejected`
- `test_adjacent_penalty_intervals_do_not_overcount_team_capacity`
- `test_persistence_updates_only_changed_records`

### Haftalık program

- `test_full_week_approved_as_one_and_visible_to_others`
- `test_lesson_entry_disabled_and_saved_lessons_do_not_block`
- `test_exact_total_and_two_days_and_no_lunch`
- `test_iskur_target_and_lessons_privacy`
- `test_weekly_change_preserves_total_and_counts_once`
- `test_stale_plan_rejected`
- `test_late_penalties_by_type_and_checkout_requires_fresh_qr`
- `test_long_delay_and_exact_twenty_minute_penalty_slot`
- `test_qr_rotates_at_thirty_minutes_and_kiosk_has_no_personal_data`

### Onay/red ve isteğe bağlı açıklama

- `test_both_managers_can_decide_without_comment`
- `test_optional_comment_is_preserved_and_limited`
- `test_shared_notifications_and_worker_cannot_decide`
- `test_removed_actions_rejected_for_every_role`
- `test_case_can_close_without_note_but_photo_still_required`

### Eski kayıt ve fotoğraf aktarımı

- `test_old_password_and_idempotent_import`
- `test_full_photo_restore_and_backup`
- `test_restore_rejects_path_traversal`

### Normal mesai/ceza planlayıcı

- `test_five_hour_penalty_is_a_single_weekly_request_with_automatic_summary`
- `test_zero_debt_excess_overlap_and_double_submission_rejected`
- `test_penalty_changes_are_compared_and_revalidated_at_approval`
- `test_changed_debt_and_capacity_are_rechecked`
- `test_missed_old_penalty_can_be_scheduled_again`
- `test_normal_change_needs_no_typed_reason_and_notifies_exact_difference`
- `test_leave_and_special_need_no_notification_text`
- `test_last_penalty_minute_can_be_planned_after_partial_credit`
- `test_regular_penalty_still_requires_five_minute_steps`

### Pazartesi teyidi, talepler ve unutulan giriş/çıkış

- `test_twelve_hour_boundary_and_later_approval`
- `test_missing_attendance_only_created_on_approval_no_duplicates`
- `test_employee_cannot_reply_without_manager_question`
- `test_person_editor_saves_rules_and_automatically_grants_access`
- `test_monday_continue_confirms_existing_program_and_rejects_other_week`
- `test_monday_copy_goes_to_manager_and_does_not_create_approved_shifts`
