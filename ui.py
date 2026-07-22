"""Configuration dialog for engines and note-type profiles."""

from __future__ import annotations

from typing import Dict, List, Optional, Set

from aqt import mw
from aqt.qt import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    Qt,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from aqt.utils import showInfo, showWarning, tooltip

from .addon import load_config, save_config
from .config import (
    ENGINE_AIVIS,
    ENGINE_IRODORI,
    ENGINE_KOKORO,
    ENGINE_LABELS,
    ENGINE_PIPER,
    AppConfig,
    EngineSettings,
    Profile,
    validate_config,
)
from .engines import (
    EngineError,
    check_aivis,
    check_irodori,
    check_kokoro,
    check_piper,
    list_aivis_speakers,
    list_irodori_voices,
    list_kokoro_voices,
)


class ConfigDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Batch TTS Audio Settings")
        self.setMinimumSize(860, 700)

        self.config = load_config()
        self.profiles = [Profile.from_dict(profile.to_dict()) for profile in self.config.profiles]
        self._current_index = -1
        self._loading = False
        self._note_fields = self._collect_note_fields()

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_engines_tab(), "Engines")
        self.tabs.addTab(self._build_profiles_tab(), "Profiles")
        root.addWidget(self.tabs, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._populate_profile_list()
        if self.profiles:
            self.profile_list.setCurrentRow(0)
        else:
            self._set_profile_form_enabled(False)

    # ------------------------------------------------------------------
    # Engine settings
    # ------------------------------------------------------------------

    def _build_engines_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)

        behavior = QGroupBox("Batch behavior")
        behavior_form = QFormLayout(behavior)
        self.skip_populated = QCheckBox("Leave fields that already contain audio unchanged")
        self.skip_populated.setChecked(self.config.skip_populated_fields)
        behavior_form.addRow(self.skip_populated)
        layout.addWidget(behavior)

        aivis = QGroupBox("AivisSpeech")
        aivis_form = QFormLayout(aivis)
        self.aivis_url = QLineEdit(self.config.engines.aivis_url)
        aivis_form.addRow("Server URL", self.aivis_url)
        aivis_actions = QHBoxLayout()
        aivis_check = QPushButton("Check connection")
        aivis_check.clicked.connect(self._check_aivis)
        speakers = QPushButton("Show speakers")
        speakers.clicked.connect(self._show_aivis_speakers)
        self.aivis_status = QLabel("Not checked")
        aivis_actions.addWidget(aivis_check)
        aivis_actions.addWidget(speakers)
        aivis_actions.addWidget(self.aivis_status, 1)
        aivis_form.addRow(aivis_actions)
        layout.addWidget(aivis)

        irodori = QGroupBox("Irodori-TTS")
        irodori_form = QFormLayout(irodori)
        self.irodori_url = QLineEdit(self.config.engines.irodori_url)
        self.irodori_model = QLineEdit(self.config.engines.irodori_model)
        self.irodori_voice = QComboBox()
        self.irodori_voice.setEditable(True)
        self.irodori_voice.addItems(["jvs001_male", "jvs002_female"])
        self.irodori_voice.setCurrentText(self.config.engines.irodori_voice)
        self.irodori_steps = QSpinBox()
        self.irodori_steps.setRange(4, 100)
        self.irodori_steps.setValue(self.config.engines.irodori_num_steps)
        self.irodori_seed = QSpinBox()
        self.irodori_seed.setRange(0, 2_147_483_647)
        self.irodori_seed.setValue(self.config.engines.irodori_seed)
        self.irodori_speaker_guidance = QDoubleSpinBox()
        self.irodori_speaker_guidance.setRange(0.0, 10.0)
        self.irodori_speaker_guidance.setDecimals(1)
        self.irodori_speaker_guidance.setSingleStep(0.5)
        self.irodori_speaker_guidance.setValue(self.config.engines.irodori_cfg_scale_speaker)
        irodori_form.addRow("Server URL", self.irodori_url)
        irodori_form.addRow("Model", self.irodori_model)
        irodori_form.addRow("Reference voice", self.irodori_voice)
        voice_hint = QLabel(
            "jvs001_male is the default; choose jvs002_female for the curated female voice."
        )
        voice_hint.setWordWrap(True)
        irodori_form.addRow("", voice_hint)
        irodori_form.addRow("Quality steps", self.irodori_steps)
        irodori_form.addRow("Seed", self.irodori_seed)
        irodori_form.addRow("Speaker guidance", self.irodori_speaker_guidance)
        irodori_actions = QHBoxLayout()
        irodori_check = QPushButton("Check connection")
        irodori_check.clicked.connect(self._check_irodori)
        irodori_voices = QPushButton("Load voices")
        irodori_voices.clicked.connect(self._load_irodori_voices)
        self.irodori_status = QLabel("Not checked")
        irodori_actions.addWidget(irodori_check)
        irodori_actions.addWidget(irodori_voices)
        irodori_actions.addWidget(self.irodori_status, 1)
        irodori_form.addRow(irodori_actions)
        layout.addWidget(irodori)

        kokoro = QGroupBox("Kokoro-82M (English)")
        kokoro_form = QFormLayout(kokoro)
        self.kokoro_url = QLineEdit(self.config.engines.kokoro_url)
        self.kokoro_voice = QComboBox()
        self.kokoro_voice.setEditable(True)
        self.kokoro_voice.addItems(["af_heart", "af_bella", "af_nicole", "am_adam", "am_michael"])
        self.kokoro_voice.setCurrentText(self.config.engines.kokoro_voice)
        kokoro_form.addRow("Fallback server URL", self.kokoro_url)
        kokoro_form.addRow("Voice", self.kokoro_voice)
        kokoro_actions = QHBoxLayout()
        kokoro_check = QPushButton("Check connection")
        kokoro_check.clicked.connect(self._check_kokoro)
        kokoro_voices = QPushButton("Load voices")
        kokoro_voices.clicked.connect(self._load_kokoro_voices)
        self.kokoro_status = QLabel("Not checked")
        kokoro_actions.addWidget(kokoro_check)
        kokoro_actions.addWidget(kokoro_voices)
        kokoro_actions.addWidget(self.kokoro_status, 1)
        kokoro_form.addRow(kokoro_actions)
        layout.addWidget(kokoro)

        piper = QGroupBox("Piper")
        piper_form = QFormLayout(piper)
        self.piper_executable = QLineEdit(self.config.engines.piper_executable)
        piper_form.addRow(
            "Executable", self._path_picker(self.piper_executable, self._browse_piper)
        )
        piper_actions = QHBoxLayout()
        piper_check = QPushButton("Check executable")
        piper_check.clicked.connect(self._check_piper)
        self.piper_status = QLabel("Not checked")
        piper_actions.addWidget(piper_check)
        piper_actions.addWidget(self.piper_status, 1)
        piper_form.addRow(piper_actions)
        layout.addWidget(piper)
        layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        return scroll

    # ------------------------------------------------------------------
    # Profiles
    # ------------------------------------------------------------------

    def _build_profiles_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        hint = QLabel("Each enabled profile maps one Anki note type to its text and audio fields.")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_profile_sidebar())
        splitter.addWidget(self._build_profile_editor())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([240, 620])
        layout.addWidget(splitter, 1)
        return tab

    def _build_profile_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setMinimumWidth(220)
        layout = QVBoxLayout(sidebar)
        self.profile_list = QListWidget()
        self.profile_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.profile_list.currentRowChanged.connect(self._profile_selected)
        layout.addWidget(self.profile_list, 1)

        first_row = QHBoxLayout()
        add_button = QPushButton("Add")
        add_button.clicked.connect(self._add_profile)
        duplicate_button = QPushButton("Duplicate")
        duplicate_button.clicked.connect(self._duplicate_profile)
        first_row.addWidget(add_button)
        first_row.addWidget(duplicate_button)
        layout.addLayout(first_row)

        second_row = QHBoxLayout()
        remove_button = QPushButton("Remove")
        remove_button.clicked.connect(self._remove_profile)
        up_button = QPushButton("↑")
        up_button.setToolTip("Move profile up")
        up_button.clicked.connect(lambda: self._move_profile(-1))
        down_button = QPushButton("↓")
        down_button.setToolTip("Move profile down")
        down_button.clicked.connect(lambda: self._move_profile(1))
        second_row.addWidget(remove_button)
        second_row.addStretch(1)
        second_row.addWidget(up_button)
        second_row.addWidget(down_button)
        layout.addLayout(second_row)
        return sidebar

    def _build_profile_editor(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.profile_container = container
        layout = QVBoxLayout(container)

        identity = QGroupBox("Profile")
        identity_form = QFormLayout(identity)
        self.profile_enabled = QCheckBox("Use this profile during batch generation")
        self.profile_name = QLineEdit()
        self.profile_name.textChanged.connect(self._profile_name_changed)
        self.note_type = QComboBox()
        self.note_type.setEditable(True)
        self.note_type.addItems(sorted(self._note_fields))
        self.note_type.currentTextChanged.connect(self._note_type_changed)
        identity_form.addRow(self.profile_enabled)
        identity_form.addRow("Profile name", self.profile_name)
        identity_form.addRow("Anki note type", self.note_type)
        layout.addWidget(identity)

        primary = QGroupBox("Primary voice")
        primary_form = QFormLayout(primary)
        self.primary_engine = self._engine_combo()
        self.primary_engine.currentIndexChanged.connect(self._update_primary_visibility)
        self.speaker_id = QSpinBox()
        self.speaker_id.setRange(0, 2_147_483_647)
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.25, 4.0)
        self.speed.setSingleStep(0.05)
        self.speed.setDecimals(2)
        self.primary_piper_model = QLineEdit()
        self.primary_speaker_label = QLabel("Aivis speaker ID")
        self.primary_speed_label = QLabel("Speaking speed")
        self.primary_piper_label = QLabel("Piper model")
        primary_form.addRow("Engine", self.primary_engine)
        primary_form.addRow(self.primary_speaker_label, self.speaker_id)
        primary_form.addRow(self.primary_speed_label, self.speed)
        primary_form.addRow(
            self.primary_piper_label,
            self._path_picker(
                self.primary_piper_model,
                lambda: self._browse_model(self.primary_piper_model),
            ),
        )
        self.primary_piper_row = primary_form.itemAt(
            primary_form.rowCount() - 1,
            QFormLayout.ItemRole.FieldRole,
        ).widget()
        layout.addWidget(primary)

        fields = QGroupBox("Field mapping")
        fields_form = QFormLayout(fields)
        self.word_text_field = self._field_combo()
        self.word_audio_field = self._field_combo()
        self.sentence_enabled = QCheckBox("Generate sentence audio")
        self.sentence_enabled.toggled.connect(self._update_sentence_visibility)
        self.sentence_text_field = self._field_combo()
        self.sentence_audio_field = self._field_combo()
        fields_form.addRow("Word / expression text", self.word_text_field)
        fields_form.addRow("Word / expression audio", self.word_audio_field)
        fields_form.addRow(self.sentence_enabled)
        self.sentence_text_label = QLabel("Sentence text")
        self.sentence_audio_label = QLabel("Sentence audio")
        fields_form.addRow(self.sentence_text_label, self.sentence_text_field)
        fields_form.addRow(self.sentence_audio_label, self.sentence_audio_field)
        layout.addWidget(fields)

        extra = QGroupBox("Additional audio")
        extra_form = QFormLayout(extra)
        self.extra_enabled = QCheckBox("Generate one additional audio field")
        self.extra_enabled.toggled.connect(self._update_extra_visibility)
        self.extra_text_field = self._field_combo()
        self.extra_audio_field = self._field_combo()
        self.extra_engine = self._engine_combo()
        self.extra_engine.currentIndexChanged.connect(self._update_extra_visibility)
        self.extra_piper_model = QLineEdit()
        extra_form.addRow(self.extra_enabled)
        self.extra_text_label = QLabel("Source text")
        self.extra_audio_label = QLabel("Audio output")
        self.extra_engine_label = QLabel("Engine")
        self.extra_piper_label = QLabel("Piper model")
        extra_form.addRow(self.extra_text_label, self.extra_text_field)
        extra_form.addRow(self.extra_audio_label, self.extra_audio_field)
        extra_form.addRow(self.extra_engine_label, self.extra_engine)
        extra_form.addRow(
            self.extra_piper_label,
            self._path_picker(
                self.extra_piper_model,
                lambda: self._browse_model(self.extra_piper_model),
            ),
        )
        self.extra_piper_row = extra_form.itemAt(
            extra_form.rowCount() - 1,
            QFormLayout.ItemRole.FieldRole,
        ).widget()
        layout.addWidget(extra)
        layout.addStretch(1)

        scroll.setWidget(container)
        return scroll

    # ------------------------------------------------------------------
    # Profile state
    # ------------------------------------------------------------------

    def _populate_profile_list(self) -> None:
        self._loading = True
        self.profile_list.clear()
        for profile in self.profiles:
            self.profile_list.addItem(profile.name)
        self._loading = False

    def _profile_selected(self, index: int) -> None:
        if self._loading:
            return
        self._store_current_profile()
        if index < 0 or index >= len(self.profiles):
            self._current_index = -1
            self._set_profile_form_enabled(False)
            return
        self._load_profile(index)

    def _load_profile(self, index: int) -> None:
        profile = self.profiles[index]
        self._loading = True
        self._current_index = index
        self._set_profile_form_enabled(True)
        self.profile_enabled.setChecked(profile.enabled)
        self.profile_name.setText(profile.name)
        self.note_type.setCurrentText(profile.note_type)
        self._refresh_field_choices(profile.note_type)
        self._set_engine(self.primary_engine, profile.primary_engine)
        self.speaker_id.setValue(profile.aivis_speaker_id)
        self.speed.setValue(profile.speed)
        self.primary_piper_model.setText(profile.piper_model)
        self.word_text_field.setCurrentText(profile.word_text_field)
        self.word_audio_field.setCurrentText(profile.word_audio_field)
        self.sentence_enabled.setChecked(profile.sentence_enabled)
        self.sentence_text_field.setCurrentText(profile.sentence_text_field)
        self.sentence_audio_field.setCurrentText(profile.sentence_audio_field)
        self.extra_enabled.setChecked(profile.extra_enabled)
        self.extra_text_field.setCurrentText(profile.extra_text_field)
        self.extra_audio_field.setCurrentText(profile.extra_audio_field)
        self._set_engine(self.extra_engine, profile.extra_engine)
        self.extra_piper_model.setText(profile.extra_piper_model)
        self._loading = False
        self._update_primary_visibility()
        self._update_sentence_visibility()
        self._update_extra_visibility()

    def _store_current_profile(self) -> None:
        if self._loading or not (0 <= self._current_index < len(self.profiles)):
            return
        profile = self.profiles[self._current_index]
        profile.name = self.profile_name.text().strip() or "Unnamed profile"
        profile.enabled = self.profile_enabled.isChecked()
        profile.note_type = self.note_type.currentText().strip()
        profile.primary_engine = str(self.primary_engine.currentData())
        profile.aivis_speaker_id = self.speaker_id.value()
        profile.speed = self.speed.value()
        profile.piper_model = self.primary_piper_model.text().strip()
        profile.word_text_field = self.word_text_field.currentText().strip()
        profile.word_audio_field = self.word_audio_field.currentText().strip()
        profile.sentence_enabled = self.sentence_enabled.isChecked()
        profile.sentence_text_field = self.sentence_text_field.currentText().strip()
        profile.sentence_audio_field = self.sentence_audio_field.currentText().strip()
        profile.extra_enabled = self.extra_enabled.isChecked()
        profile.extra_text_field = self.extra_text_field.currentText().strip()
        profile.extra_audio_field = self.extra_audio_field.currentText().strip()
        profile.extra_engine = str(self.extra_engine.currentData())
        profile.extra_piper_model = self.extra_piper_model.text().strip()
        item = self.profile_list.item(self._current_index)
        if item:
            item.setText(profile.name)

    def _add_profile(self) -> None:
        self._store_current_profile()
        name = self._unique_profile_name("New profile")
        self.profiles.append(Profile(name=name))
        self.profile_list.addItem(name)
        self.profile_list.setCurrentRow(len(self.profiles) - 1)

    def _duplicate_profile(self) -> None:
        if not (0 <= self._current_index < len(self.profiles)):
            return
        self._store_current_profile()
        source = self.profiles[self._current_index]
        duplicate = source.duplicate(self._unique_profile_name(f"{source.name} copy"))
        insert_at = self._current_index + 1
        self.profiles.insert(insert_at, duplicate)
        self.profile_list.insertItem(insert_at, duplicate.name)
        self.profile_list.setCurrentRow(insert_at)

    def _remove_profile(self) -> None:
        if not (0 <= self._current_index < len(self.profiles)):
            return
        profile = self.profiles[self._current_index]
        answer = QMessageBox.question(
            self,
            "Remove profile",
            f"Remove '{profile.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        index = self._current_index
        self._loading = True
        self.profiles.pop(index)
        self.profile_list.takeItem(index)
        self._current_index = -1
        self._loading = False
        if self.profiles:
            self.profile_list.setCurrentRow(min(index, len(self.profiles) - 1))
        else:
            self._set_profile_form_enabled(False)

    def _move_profile(self, offset: int) -> None:
        index = self._current_index
        target = index + offset
        if not (0 <= index < len(self.profiles) and 0 <= target < len(self.profiles)):
            return
        self._store_current_profile()
        self.profiles[index], self.profiles[target] = (
            self.profiles[target],
            self.profiles[index],
        )
        self._loading = True
        item = self.profile_list.takeItem(index)
        self.profile_list.insertItem(target, item)
        self.profile_list.setCurrentRow(target)
        self._loading = False
        self._load_profile(target)

    # ------------------------------------------------------------------
    # Dynamic form behavior
    # ------------------------------------------------------------------

    def _collect_note_fields(self) -> Dict[str, Set[str]]:
        output: Dict[str, Set[str]] = {}
        for name in mw.col.models.all_names():
            model = mw.col.models.by_name(name)
            if model:
                output[name] = {str(field["name"]) for field in model.get("flds", [])}
        return output

    def _note_type_changed(self, name: str) -> None:
        if not self._loading:
            self._refresh_field_choices(name.strip())

    def _refresh_field_choices(self, note_type: str) -> None:
        choices = sorted(self._note_fields.get(note_type, set()))
        for combo in self._field_combos:
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("")
            combo.addItems(choices)
            combo.setCurrentText(current)
            combo.blockSignals(False)

    def _update_primary_visibility(self) -> None:
        engine = self.primary_engine.currentData()
        is_aivis = engine == ENGINE_AIVIS
        has_speed = engine in (ENGINE_AIVIS, ENGINE_IRODORI, ENGINE_KOKORO)
        is_piper = engine == ENGINE_PIPER
        self.primary_speaker_label.setVisible(is_aivis)
        self.speaker_id.setVisible(is_aivis)
        self.primary_speed_label.setVisible(has_speed)
        self.speed.setVisible(has_speed)
        self.primary_piper_label.setVisible(is_piper)
        if self.primary_piper_row:
            self.primary_piper_row.setVisible(is_piper)

    def _update_sentence_visibility(self) -> None:
        visible = self.sentence_enabled.isChecked()
        self.sentence_text_label.setVisible(visible)
        self.sentence_text_field.setVisible(visible)
        self.sentence_audio_label.setVisible(visible)
        self.sentence_audio_field.setVisible(visible)

    def _update_extra_visibility(self) -> None:
        visible = self.extra_enabled.isChecked()
        for widget in (
            self.extra_text_label,
            self.extra_text_field,
            self.extra_audio_label,
            self.extra_audio_field,
            self.extra_engine_label,
            self.extra_engine,
        ):
            widget.setVisible(visible)
        piper_visible = visible and self.extra_engine.currentData() == ENGINE_PIPER
        self.extra_piper_label.setVisible(piper_visible)
        if self.extra_piper_row:
            self.extra_piper_row.setVisible(piper_visible)

    def _profile_name_changed(self, name: str) -> None:
        if self._loading or not (0 <= self._current_index < len(self.profiles)):
            return
        item = self.profile_list.item(self._current_index)
        if item:
            item.setText(name.strip() or "Unnamed profile")

    # ------------------------------------------------------------------
    # Helpers and connection checks
    # ------------------------------------------------------------------

    def _field_combo(self) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        if not hasattr(self, "_field_combos"):
            self._field_combos: List[QComboBox] = []
        self._field_combos.append(combo)
        return combo

    def _engine_combo(self) -> QComboBox:
        combo = QComboBox()
        for engine, label in ENGINE_LABELS.items():
            combo.addItem(label, engine)
        return combo

    @staticmethod
    def _set_engine(combo: QComboBox, engine: str) -> None:
        index = combo.findData(engine)
        combo.setCurrentIndex(max(index, 0))

    @staticmethod
    def _path_picker(edit: QLineEdit, callback) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        browse = QPushButton("Browse…")
        browse.clicked.connect(callback)
        layout.addWidget(edit, 1)
        layout.addWidget(browse)
        return widget

    def _browse_piper(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Piper executable",
            self.piper_executable.text(),
            "Executable (*.exe);;All files (*)",
        )
        if path:
            self.piper_executable.setText(path)

    def _browse_model(self, target: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Piper model",
            target.text(),
            "ONNX model (*.onnx);;All files (*)",
        )
        if path:
            target.setText(path)

    def _settings_from_form(self) -> EngineSettings:
        return EngineSettings.from_dict(
            {
                "aivis_url": self.aivis_url.text(),
                "irodori_url": self.irodori_url.text(),
                "irodori_model": self.irodori_model.text(),
                "irodori_voice": self.irodori_voice.currentText(),
                "irodori_num_steps": self.irodori_steps.value(),
                "irodori_seed": self.irodori_seed.value(),
                "irodori_cfg_scale_speaker": self.irodori_speaker_guidance.value(),
                "kokoro_url": self.kokoro_url.text(),
                "kokoro_voice": self.kokoro_voice.currentText(),
                "piper_executable": self.piper_executable.text(),
            }
        )

    @staticmethod
    def _set_status(label: QLabel, message: str, ok: bool) -> None:
        color = "#2e8b57" if ok else "#c0392b"
        symbol = "●" if ok else "✕"
        label.setText(f"{symbol} {message}")
        label.setStyleSheet(f"color: {color};")

    def _check_aivis(self) -> None:
        try:
            message = check_aivis(self._settings_from_form())
            self._set_status(self.aivis_status, message, True)
        except EngineError as error:
            self._set_status(self.aivis_status, str(error), False)

    def _show_aivis_speakers(self) -> None:
        try:
            speakers = list_aivis_speakers(self._settings_from_form())
        except EngineError as error:
            showWarning(str(error), parent=self, title="AivisSpeech speakers")
            return
        if not speakers:
            showInfo("No speakers were returned.", parent=self)
            return
        lines = [f"{speaker_id:>12}  {name}" for speaker_id, name in speakers]
        showInfo(
            "Available AivisSpeech speakers:\n\n" + "\n".join(lines),
            parent=self,
            title="AivisSpeech speakers",
        )

    def _check_irodori(self) -> None:
        try:
            message = check_irodori(self._settings_from_form())
            self._set_status(self.irodori_status, message, True)
        except EngineError as error:
            self._set_status(self.irodori_status, str(error), False)

    def _load_irodori_voices(self) -> None:
        try:
            voices = list_irodori_voices(self._settings_from_form())
        except EngineError as error:
            self._set_status(self.irodori_status, str(error), False)
            return
        current = self.irodori_voice.currentText()
        self.irodori_voice.clear()
        self.irodori_voice.addItems(voices)
        self.irodori_voice.setCurrentText(current if current in voices else voices[0])
        self._set_status(
            self.irodori_status,
            f"Loaded {len(voices)} reference voices",
            True,
        )

    def _check_kokoro(self) -> None:
        try:
            message = check_kokoro(self._settings_from_form())
            self._set_status(self.kokoro_status, message, True)
        except EngineError as error:
            self._set_status(self.kokoro_status, str(error), False)

    def _load_kokoro_voices(self) -> None:
        try:
            voices = list_kokoro_voices(self._settings_from_form())
        except EngineError as error:
            self._set_status(self.kokoro_status, str(error), False)
            return
        current = self.kokoro_voice.currentText()
        self.kokoro_voice.clear()
        self.kokoro_voice.addItems(voices)
        self.kokoro_voice.setCurrentText(current if current in voices else voices[0])
        self._set_status(self.kokoro_status, f"Loaded {len(voices)} voices", True)

    def _check_piper(self) -> None:
        try:
            message = check_piper(self._settings_from_form())
            self._set_status(self.piper_status, message, True)
        except EngineError as error:
            self._set_status(self.piper_status, str(error), False)

    def _unique_profile_name(self, base: str) -> str:
        names = {profile.name for profile in self.profiles}
        if base not in names:
            return base
        number = 2
        while f"{base} {number}" in names:
            number += 1
        return f"{base} {number}"

    def _set_profile_form_enabled(self, enabled: bool) -> None:
        self.profile_container.setEnabled(enabled)

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------

    def _save(self) -> None:
        self._store_current_profile()
        config = AppConfig(
            skip_populated_fields=self.skip_populated.isChecked(),
            engines=self._settings_from_form(),
            profiles=self.profiles,
        )
        issues = validate_config(config, self._note_fields)
        errors = [issue.message for issue in issues if issue.severity == "error"]
        warnings = [issue.message for issue in issues if issue.severity == "warning"]
        if errors:
            self.tabs.setCurrentIndex(1)
            showWarning(
                "Please fix these settings:\n\n" + "\n".join(f"• {message}" for message in errors),
                parent=self,
                title="Batch TTS Audio",
            )
            return

        save_config(config)
        if warnings:
            showInfo(
                "Settings saved with warnings:\n\n"
                + "\n".join(f"• {message}" for message in warnings),
                parent=self,
                title="Batch TTS Audio",
            )
        else:
            tooltip("Batch TTS Audio settings saved.", parent=self)
        self.accept()
