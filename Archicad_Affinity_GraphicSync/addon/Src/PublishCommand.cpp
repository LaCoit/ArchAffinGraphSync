#include "APIEnvir.h"
#include "ACAPinc.h"

#include "DGModule.hpp"
#include "Location.hpp"

#include "Core/JobContract.hpp"
#include "Core/Staging.hpp"
#include "PublishCommand.hpp"

#include <cstdio>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;

namespace GraphicSync {

namespace {

const char PublisherSetName[] = "Graphic Sync";
const char ArchicadVersion[] = "30";
const char ReportFileName[] = "addon-ultima-execucao.txt";

// Utilizador desistiu: termina sem mostrar erro.
struct Cancelled {};


// --- Conversões e mensagens ------------------------------------------------------------------------------------------

GS::UniString FromUtf8 (const std::string& text)
{
	return GS::UniString (text.c_str (), CC_UTF8);
}

std::string ToUtf8 (const GS::UniString& text)
{
	return std::string (text.ToCStr (0, MaxUSize, CC_UTF8).Get ());
}

std::string ToGuidText (const API_Guid& guid)
{
	return NormalizeGuid (ToUtf8 (APIGuidToString (guid)));
}

std::string ErrorText (const std::string& what, GSErrCode err)
{
	return what + " (erro " + std::to_string (err) + ")";
}

void Require (GSErrCode err, const std::string& what)
{
	if (err != NoError)
		throw std::runtime_error (ErrorText (what, err));
}

void ShowMessage (short type, const std::string& title, const std::string& text)
{
	DGAlert (type, FromUtf8 ("Graphic Sync"), FromUtf8 (title), FromUtf8 (text), FromUtf8 ("OK"));
}

bool Ask (short type, const std::string& title, const std::string& text, const std::string& yes)
{
	return DGAlert (type, FromUtf8 ("Graphic Sync"), FromUtf8 (title), FromUtf8 (text), FromUtf8 (yes), FromUtf8 ("Cancelar")) == DG_OK;
}

std::string BulletList (const std::vector<std::string>& lines)
{
	const size_t maxLines = 12;
	std::string text;
	for (size_t i = 0; i < lines.size () && i < maxLines; ++i)
		text += "- " + lines[i] + "\n";
	if (lines.size () > maxLines)
		text += "- ... e mais " + std::to_string (lines.size () - maxLines) + " (ver " + ReportFileName + ")\n";
	return text;
}


// --- Registo da execução ---------------------------------------------------------------------------------------------
// Guarda os valores devolvidos pela API, para se poder confirmar no Archicad o que hoje é só hipótese.

class Report {
public:
	void Add (const std::string& line)
	{
		text += line + "\n";
	}

	void Save (const fs::path& projectDirectory) const noexcept
	{
		try {
			fs::create_directory (projectDirectory);		// o registo é mais útil quando o comando falha logo na primeira vez
			WriteFileAtomically (projectDirectory / ReportFileName, text);
		} catch (...) {
			// o registo é só diagnóstico: não pode estragar o resultado do comando
		}
	}

private:
	std::string text;
};


// --- Projeto e Publisher Set -----------------------------------------------------------------------------------------

fs::path GetSavedProjectFile ()
{
	API_ProjectInfo projectInfo;
	Require (ACAPI_ProjectOperation_Project (&projectInfo), "Não há projeto aberto");
	if (projectInfo.teamwork)
		throw std::runtime_error ("Projetos Teamwork ainda não são suportados.");
	if (projectInfo.untitled || projectInfo.location == nullptr)
		throw std::runtime_error ("Guarde primeiro o projeto (.pln). A pasta GraphicSync é criada ao lado dele.");

	GS::UniString path;
	Require (projectInfo.location->ToPath (&path), "Não foi possível obter o caminho do projeto");
	return PathFromUtf8 (ToUtf8 (path));
}


API_NavigatorSet FindPublisherSet ()
{
	Int32 setCount = 0;
	Require (ACAPI_Navigator_GetNavigatorSetNum (&setCount), "Não foi possível listar os Publisher Sets");

	API_NavigatorSet found = {};
	int matches = 0;
	for (Int32 i = 0; i < setCount; ++i) {
		API_NavigatorSet set = {};
		set.mapId = API_PublisherSets;
		Int32 index = i;
		Require (ACAPI_Navigator_GetNavigatorSet (&set, &index), "Não foi possível ler um Publisher Set");
		if (std::string (set.name) == PublisherSetName) {
			found = set;
			++matches;
		}
	}
	if (matches != 1) {
		throw std::runtime_error (std::string (matches == 0 ? "Não existe" : "Existe mais do que um") + " Publisher Set chamado \"" + PublisherSetName
			+ "\".\n\nCrie um só, com esse nome exato, adicione os Layouts a sincronizar e escolha o formato PDF.");
	}
	return found;
}


// --- Itens do Publisher → Layouts ------------------------------------------------------------------------------------

struct LayoutItem {
	API_Guid			publisherItem = APINULLGuid;
	API_DatabaseUnId	database = {};
	PublishedLayout		data;

	std::string Label () const
	{
		return data.sourceLayoutId.empty () ? data.sourceLayoutName : data.sourceLayoutId + " " + data.sourceLayoutName;
	}
};


std::vector<std::string> GetAllLayoutGuids ()
{
	GS::Array<API_DatabaseUnId> databases;
	Require (ACAPI_Database_GetLayoutDatabases (nullptr, &databases), "Não foi possível listar os Layouts do projeto");
	std::vector<std::string> guids;
	for (const API_DatabaseUnId& database : databases)
		guids.push_back (ToGuidText (database.elemSetId));
	return guids;
}


std::string LayoutGuidOf (const API_NavigatorItem& item)
{
	return item.db.typeID == APIWind_LayoutID ? ToGuidText (item.db.databaseUnId.elemSetId) : std::string ();
}


// O GUID do Layout é o da sua base de dados (API_DatabaseUnId), nunca o do item do Navigator nem o do Publisher.
// É lido por duas vias, que têm de concordar: o db do próprio item e o db do item de origem (sourceGuid).
ResolvedLayout ResolvePublisherItem (const API_NavigatorItem& item, const std::vector<std::string>& knownLayouts, Report& report)
{
	const std::string direct = LayoutGuidOf (item);

	std::string viaSource;
	GSErrCode sourceErr = NoError;
	if (item.sourceGuid != APINULLGuid) {
		API_NavigatorItem source = {};
		source.mapId = API_LayoutMap;
		sourceErr = ACAPI_Navigator_GetNavigatorItem (&item.sourceGuid, &source);
		if (sourceErr == NoError)
			viaSource = LayoutGuidOf (source);
	}

	const ResolvedLayout resolved = ResolveLayout (direct, viaSource, knownLayouts);
	report.Add ("item \"" + ToUtf8 (GS::UniString (item.uName)) + "\""
		+ " guid=" + ToGuidText (item.guid)
		+ " itemType=" + std::to_string (static_cast<int> (item.itemType))
		+ " db.typeID=" + std::to_string (static_cast<int> (item.db.typeID))
		+ " layout(db)=" + direct
		+ " sourceGuid=" + ToGuidText (item.sourceGuid)
		+ " layout(source)=" + viaSource
		+ " erroSource=" + std::to_string (sourceErr)
		+ " mimeType=\"" + ToUtf8 (GS::UniString (item.mimeType)) + "\""
		+ " resultado=" + std::to_string (static_cast<int> (resolved.status)));
	return resolved;
}


void ReadLayoutData (LayoutItem& layout, Report& report)
{
	API_LayoutInfo info = {};
	const GSErrCode err = ACAPI_Navigator_GetLayoutSets (&info, &layout.database);
	delete info.customData;
	info.customData = nullptr;
	Require (err, "Não foi possível ler o tamanho de um Layout");
	layout.data.sourceLayoutName = ToUtf8 (GS::UniString (info.layoutName));
	layout.data.pageWidthMm = info.sizeX;
	layout.data.pageHeightMm = info.sizeY;

	API_DatabaseInfo database = {};
	database.typeID = APIWind_LayoutID;
	database.databaseUnId = layout.database;
	Require (ACAPI_Window_GetDatabaseInfo (&database), "Não foi possível ler o ID de um Layout");
	layout.data.sourceLayoutId = ToUtf8 (GS::UniString (database.ref));

	report.Add ("layout " + layout.data.sourceLayoutGuid + " \"" + layout.Label () + "\" "
		+ FormatMillimetres (info.sizeX) + "x" + FormatMillimetres (info.sizeY) + " mm, layoutPageNumber=" + std::to_string (info.layoutPageNumber));
}


void CollectLayouts (const API_Guid& parent, const std::vector<std::string>& knownLayouts, std::set<std::string>& seen,
					 std::vector<LayoutItem>& layouts, std::vector<std::string>& ignored, std::vector<std::string>& notPdf, Report& report)
{
	API_NavigatorItem parentItem = {};
	parentItem.guid = parent;
	parentItem.mapId = API_PublisherSets;
	GS::Array<API_NavigatorItem> children;
	Require (ACAPI_Navigator_GetNavigatorChildrenItems (&parentItem, &children), "Não foi possível ler os itens do Publisher Set");

	for (const API_NavigatorItem& item : children) {
		const std::string name = ToUtf8 (GS::UniString (item.uName));
		const ResolvedLayout resolved = ResolvePublisherItem (item, knownLayouts, report);

		if (resolved.status == LayoutResolution::NotALayout) {
			Int32 childCount = 0;
			API_NavigatorItem self = {};
			self.guid = item.guid;
			self.mapId = API_PublisherSets;
			const GSErrCode err = ACAPI_Navigator_GetNavigatorChildNum (&self, &childCount);
			if (err == NoError && childCount > 0)
				CollectLayouts (item.guid, knownLayouts, seen, layouts, ignored, notPdf, report);
			else if (item.itemType != API_FolderNavItem && item.itemType != API_SubSetNavItem)
				ignored.push_back (name + ": não é um Layout");
			continue;
		}
		if (resolved.status != LayoutResolution::Resolved) {
			ignored.push_back (name + ": não foi possível identificar o Layout com segurança");
			continue;
		}
		if (!seen.insert (resolved.layoutGuid).second) {
			ignored.push_back (name + ": Layout repetido no Publisher Set");
			continue;
		}

		LayoutItem layout;
		layout.publisherItem = item.guid;
		layout.database.elemSetId = APIGuidFromString (resolved.layoutGuid.c_str ());
		layout.data.sourceLayoutGuid = resolved.layoutGuid;
		layout.data.publisherItemGuid = ToGuidText (item.guid);
		ReadLayoutData (layout, report);
		layouts.push_back (layout);

		GS::UniString mimeType (item.mimeType);
		mimeType.SetToLowerCase ();
		if (!mimeType.IsEmpty () && !mimeType.Contains ("pdf"))
			notPdf.push_back (layout.Label ());
	}
}


// --- Drawings --------------------------------------------------------------------------------------------------------

// Repõe a base de dados ativa ao sair, mesmo com exceções.
class CurrentDatabaseGuard {
public:
	CurrentDatabaseGuard ()
	{
		Require (ACAPI_Database_GetCurrentDatabase (&original), "Não foi possível ler a base de dados ativa");
	}
	~CurrentDatabaseGuard ()
	{
		ACAPI_Database_ChangeCurrentDatabase (&original);
	}
	CurrentDatabaseGuard (const CurrentDatabaseGuard&) = delete;
	CurrentDatabaseGuard& operator= (const CurrentDatabaseGuard&) = delete;

private:
	API_DatabaseInfo original = {};
};


// Atualiza os Drawings desatualizados de um Layout e devolve um aviso (vazio se estiver tudo atualizado).
std::string UpdateDrawings (const LayoutItem& layout, Report& report)
{
	API_DatabaseInfo database = {};
	database.typeID = APIWind_LayoutID;
	database.databaseUnId = layout.database;
	GSErrCode err = ACAPI_Database_ChangeCurrentDatabase (&database);
	if (err != NoError)
		return ErrorText (layout.Label () + ": não foi possível verificar os Drawings", err);

	GS::Array<API_Guid> drawings;
	err = ACAPI_Element_GetElemList (API_DrawingID, &drawings);
	if (err != NoError)
		return ErrorText (layout.Label () + ": não foi possível listar os Drawings", err);

	// Estado documentado: 1 = atualizado, 0 = modificado, -1 = outro (por exemplo, ligação em falta).
	GS::Array<API_Guid> stale;
	size_t unknown = 0;
	for (API_Guid drawing : drawings) {
		Int32 status = -1;
		err = ACAPI_Drawing_CheckDrawingStatus (&drawing, &status);
		report.Add ("drawing " + ToGuidText (drawing) + " em \"" + layout.Label () + "\" estado=" + std::to_string (status) + " erro=" + std::to_string (err));
		if (err == APIERR_BADINDEX)
			continue;		// documentado: Drawing do Master Layout, sem estado próprio
		if (err == NoError && status == 0)
			stale.Push (drawing);
		else if (err != NoError || status != 1)
			++unknown;
	}

	size_t notUpdated = 0;
	if (!stale.IsEmpty ()) {
		err = ACAPI_Drawing_Update_Drawings (stale);
		report.Add ("atualizar " + std::to_string (stale.GetSize ()) + " drawing(s): erro=" + std::to_string (err));
		for (API_Guid drawing : stale) {
			Int32 status = -1;
			if (ACAPI_Drawing_CheckDrawingStatus (&drawing, &status) != NoError || status != 1)
				++notUpdated;
		}
	}

	std::string warning;
	if (notUpdated > 0)
		warning += " " + std::to_string (notUpdated) + " Drawing(s) desatualizado(s) que não foi possível atualizar;";
	if (unknown > 0)
		warning += " " + std::to_string (unknown) + " Drawing(s) sem estado conhecido (ligação em falta?);";
	if (warning.empty ())
		return {};
	warning.pop_back ();
	return layout.Label () + ":" + warning;
}


// --- Publicação ------------------------------------------------------------------------------------------------------

// Publica um único item numa pasta só dele: o PDF que lá aparecer é, sem dúvida, o deste Layout.
void PublishLayout (const API_NavigatorSet& publisherSet, LayoutItem& layout, const fs::path& jobDirectory, size_t index, Report& report)
{
	const fs::path itemDirectory = jobDirectory / ("item_" + std::to_string (index + 1));
	fs::create_directory (itemDirectory);

	fs::path nativePath = itemDirectory;
	nativePath.make_preferred ();
	const auto nativeText = nativePath.u8string ();
	IO::Location location (FromUtf8 (std::string (nativeText.begin (), nativeText.end ())));

	// O exemplo Navigator_Test do DevKit usa o rootGuid do set e os GUIDs dos itens do Publisher.
	API_PublishPars pars = {};
	pars.guid = publisherSet.rootGuid;
	pars.path = &location;
	GS::Array<API_Guid> selectedLinks;
	selectedLinks.Push (layout.publisherItem);

	const GSErrCode err = ACAPI_ProjectOperation_Publish (&pars, &selectedLinks);
	report.Add ("publicar \"" + layout.Label () + "\": erro=" + std::to_string (err));
	for (const fs::directory_entry& entry : fs::recursive_directory_iterator (itemDirectory))
		report.Add ("  ficheiro: " + PathToUtf8 (fs::relative (entry.path (), itemDirectory)));

	if (err == APIERR_CANCEL)
		throw Cancelled ();
	Require (err, "O Archicad não conseguiu publicar");
	layout.data.outputFile = AdoptSinglePdf (jobDirectory, itemDirectory, layout.data.sourceLayoutGuid);
}


// Devolve o ID do projeto, criando-o na primeira vez.
std::string GetProjectId (const fs::path& projectDirectory, const std::string& plnName)
{
	const ProjectId stored = ReadProjectId (projectDirectory, plnName);
	switch (stored.status) {
		case ProjectIdStatus::SamePln:
			return stored.id;
		case ProjectIdStatus::OtherPln:
			if (!Ask (DG_WARNING, "É o mesmo projeto?",
					  "Esta pasta GraphicSync foi criada por \"" + stored.plnName + "\" e o projeto aberto é \"" + plnName + "\".\n\n"
					  "Continue só se for o mesmo projeto com outro nome. Se for outro projeto, cancele e guarde-o noutra pasta.",
					  "É o mesmo"))
				throw Cancelled ();
			WriteProjectId (projectDirectory, stored.id, plnName);
			return stored.id;
		case ProjectIdStatus::Missing: {
			const std::string id = ToGuidText (GSGuid2APIGuid (GS::Guid (GS::Guid::GenerateGuid)));
			WriteProjectId (projectDirectory, id, plnName);
			return id;
		}
		case ProjectIdStatus::Invalid:
			break;
	}
	throw std::runtime_error ("O ficheiro GraphicSync/addon-project-id.txt está estragado. Reponha-o de uma cópia de segurança: um ID novo faria o motor tratar este projeto como outro.");
}


void PublishAll (const fs::path& plnFile, const fs::path& projectDirectory, Report& report)
{
	report.Add ("projeto: " + PathToUtf8 (plnFile));

	const API_NavigatorSet publisherSet = FindPublisherSet ();
	report.Add ("publisher set: guid=" + ToGuidText (publisherSet.guid) + " rootGuid=" + ToGuidText (publisherSet.rootGuid));

	std::set<std::string> seen;
	std::vector<LayoutItem> layouts;
	std::vector<std::string> ignored;
	std::vector<std::string> notPdf;
	CollectLayouts (publisherSet.rootGuid, GetAllLayoutGuids (), seen, layouts, ignored, notPdf, report);
	if (layouts.empty ())
		throw std::runtime_error (std::string ("O Publisher Set \"") + PublisherSetName + "\" não tem nenhum Layout que se possa publicar.\n\n" + BulletList (ignored));

	// Confirmação: mostra o que vai sair e o que fica de fora.
	std::vector<std::string> labels;
	for (const LayoutItem& layout : layouts)
		labels.push_back (layout.Label ());
	std::string question = BulletList (labels);
	if (!ignored.empty ())
		question += "\nFicam de fora:\n" + BulletList (ignored);
	if (!notPdf.empty ())
		question += "\nATENÇÃO, estes não parecem estar em formato PDF no Publisher Set:\n" + BulletList (notPdf);
	question += "\nOs Drawings desatualizados destes Layouts serão atualizados no projeto (o ficheiro .pln não é guardado).";
	if (!Ask (notPdf.empty () && ignored.empty () ? DG_INFORMATION : DG_WARNING, "Publicar " + std::to_string (layouts.size ()) + " Layout(s)?", question, "Publicar"))
		throw Cancelled ();

	Job job;
	job.projectId = GetProjectId (projectDirectory, PathToUtf8 (plnFile.filename ()));
	job.jobId = ToGuidText (GSGuid2APIGuid (GS::Guid (GS::Guid::GenerateGuid)));
	job.archicadVersion = ArchicadVersion;
	job.publisherSetGuid = ToGuidText (publisherSet.guid);
	job.projectDirectory = PathToUtf8 (projectDirectory);
	report.Add ("job: " + job.jobId);

	std::vector<std::string> drawingWarnings;
	{
		CurrentDatabaseGuard restoreDatabase;
		for (const LayoutItem& layout : layouts) {
			const std::string warning = UpdateDrawings (layout, report);
			if (!warning.empty ())
				drawingWarnings.push_back (warning);
		}
	}
	if (!drawingWarnings.empty ()
		&& !Ask (DG_WARNING, "Há Drawings por atualizar", BulletList (drawingWarnings) + "\nO PDF pode sair com desenhos antigos. Publicar mesmo assim?", "Publicar"))
		throw Cancelled ();

	const fs::path jobDirectory = CreateJobDirectory (projectDirectory, job.jobId);
	std::vector<std::string> failed;
	try {
		job.stagingDirectory = PathToUtf8 (jobDirectory);
		for (size_t i = 0; i < layouts.size (); ++i) {
			try {
				PublishLayout (publisherSet, layouts[i], jobDirectory, i, report);
				job.publishedLayouts.push_back (layouts[i].data);
			} catch (const std::exception& e) {
				failed.push_back (layouts[i].Label () + ": " + e.what ());
				report.Add ("FALHOU: " + failed.back ());
			}
		}
		if (job.publishedLayouts.empty ())
			throw std::runtime_error ("Nenhum Layout foi publicado.\n\n" + BulletList (failed));

		const std::vector<std::string> problems = ValidateJob (job);
		if (!problems.empty ())
			throw std::runtime_error ("O job ficou inválido e não foi entregue.\n\n" + BulletList (problems));

		// Último passo: enquanto job.json não existir, o motor não tem nada para processar.
		WriteFileAtomically (jobDirectory / "job.json", SerializeJob (job));
	} catch (...) {
		RemoveJobDirectory (projectDirectory, job.jobId);
		throw;
	}

	std::string result = "Job criado em:\n" + PathToUtf8 (jobDirectory / "job.json") + "\n";
	if (!failed.empty ())
		result += "\nNÃO foram publicados:\n" + BulletList (failed);
	if (!drawingWarnings.empty ())
		result += "\nPublicados com avisos de Drawings:\n" + BulletList (drawingWarnings);
	result += "\nO motor não é iniciado automaticamente.";
	report.Add ("job.json escrito com " + std::to_string (job.publishedLayouts.size ()) + " Layout(s)");
	ShowMessage (failed.empty () && drawingWarnings.empty () ? DG_INFORMATION : DG_WARNING,
				 std::to_string (job.publishedLayouts.size ()) + " de " + std::to_string (layouts.size ()) + " Layout(s) publicado(s)", result);
}

}


void RunPublishCommand ()
{
	Report report;
	fs::path projectDirectory;
	std::string error;
	try {
		const fs::path plnFile = GetSavedProjectFile ();
		projectDirectory = ProjectDirectoryFor (plnFile);
		PublishAll (plnFile, projectDirectory, report);
	} catch (const Cancelled&) {
		report.Add ("cancelado pelo utilizador");
	} catch (const std::exception& e) {
		error = e.what ();
	} catch (const GS::Exception& e) {
		error = "Erro interno do Archicad: " + ToUtf8 (e.GetMessage ());
	} catch (...) {
		error = "Erro desconhecido.";
	}

	if (!error.empty ()) {
		report.Add ("ERRO: " + error);
		ShowMessage (DG_ERROR, "Não foi possível publicar", error);
	}
	if (!projectDirectory.empty ())
		report.Save (projectDirectory);
}

}
