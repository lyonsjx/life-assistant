import { useEffect, useMemo, useRef, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import type { FormEvent, ReactNode } from "react";
import { CheckCircle2, Loader2, Plus } from "lucide-react";

import {
  approveFinancialStatement,
  approveImportedTransactionRaw,
  approveStatementTransactionRaw,
  applyTransactionImportRule,
  bulkApproveImportedTransactionRows,
  bulkApproveStatementTransactionRows,
  bulkExcludeImportedTransactionRows,
  bulkExcludeStatementTransactionRows,
  cleanupFinanceImports,
  createAccountImportAlias,
  createBill,
  createBudget,
  createDebt,
  createFinanceTransaction,
  createFinancialAccount,
  createSavingsGoal,
  createTransactionImportRule,
  createTransactionCategory,
  excludeImportedTransactionRaw,
  excludeStatementTransactionRaw,
  getBills,
  getBudgets,
  getAccountImportAliases,
  getDebts,
  getFinanceImportReviewRows,
  getFinanceImportRunRows,
  getFinanceImportRuns,
  getFinanceImportSettings,
  getFinanceImportStatus,
  getFinanceDashboard,
  getFinanceTransactions,
  getFinancialAccounts,
  getFinancialStatements,
  getSavingsGoals,
  getStatementTransactions,
  getTransactionImportRules,
  getTransactionCategories,
  mapFinanceImportRunAccount,
  openFinanceInbox,
  rejectFinancialStatement,
  scanFinanceImports,
  updateImportedTransactionRaw,
  updateStatementTransactionRaw,
  updateAccountImportAlias,
  updateBill,
  updateBudget,
  updateDebt,
  updateFinanceTransaction,
  updateFinancialAccount,
  updateFinanceImportSettings,
  updateSavingsGoal,
  updateTransactionImportRule,
  updateTransactionCategory,
  uploadFinanceImportFile,
} from "./api";
import { FormField, fieldDescribedBy } from "./components/forms";
import { DataCardList, DataTable, DataToolbar, PaginationControls, paginate } from "./components/data";
import { ReviewRowDrawer } from "./components/finance/ReviewRowDrawer";
import { StatementReviewRowDrawer } from "./components/finance/StatementReviewRowDrawer";
import { EmptyState, ErrorState, LoadingState, RetryButton, StatusBadge, useConfirmDialog } from "./components/ui";
import ModuleInsightsPanel from "./ModuleInsightsPanel";
import type {
  AccountImportAlias,
  Bill,
  BulkActionSummary,
  Budget,
  Debt,
  FinanceImportReviewRows,
  FinanceImportRun,
  FinanceImportRunRows,
  FinanceImportSettings,
  FinanceImportStatus,
  FinanceDashboardSummary,
  FinanceTransaction,
  FinancialAccount,
  FinancialStatement,
  ImportedTransactionRaw,
  ImportedTransactionRawUpdate,
  NewBill,
  NewBudget,
  NewDebt,
  NewFinanceTransaction,
  NewFinancialAccount,
  NewAccountImportAlias,
  NewSavingsGoal,
  NewTransactionImportRule,
  NewTransactionCategory,
  SavingsGoal,
  StatementTransactionRaw,
  StatementTransactionRawUpdate,
  TransactionImportRule,
  TransactionCategory,
} from "./types";

type FinanceView = "overview" | "accounts" | "transactions" | "budget" | "bills" | "debts" | "goals" | "imports";
type OpenReviewRow = { type: "raw"; id: number } | { type: "statement"; id: number };

const inputClass =
  "rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
const buttonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400";
const secondaryButtonClass =
  "rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800";

const currentMonth = new Date(new Date().getTime() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 7);
const today = new Date(new Date().getTime() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);

const initialAccount: NewFinancialAccount = {
  name: "",
  account_type: "checking",
  institution: "",
  balance: 0,
  currency: "USD",
  include_in_net_worth: true,
  active: true,
  source: "manual",
};

const initialCategory: NewTransactionCategory = {
  name: "",
  parent_category: "",
  category_type: "expense",
  monthly_budget_default: 0,
  active: true,
};

const initialTransaction: NewFinanceTransaction = {
  account_id: null,
  date: today,
  posted_date: null,
  description: "",
  merchant: "",
  amount: 0,
  transaction_type: "expense",
  category_id: null,
  currency: "USD",
  source: "manual",
  pending: false,
  reviewed: true,
  is_recurring: false,
  notes: "",
};

const initialBudget: NewBudget = {
  month: Number(currentMonth.slice(5, 7)),
  year: Number(currentMonth.slice(0, 4)),
  category_id: null,
  budgeted_amount: 0,
  actual_amount: 0,
  notes: "",
};

const initialBill: NewBill = {
  name: "",
  amount: 0,
  due_day: 1,
  due_date: null,
  frequency: "monthly",
  account_id: null,
  category_id: null,
  autopay: false,
  reminder_days_before: 3,
  active: true,
};

const initialDebt: NewDebt = {
  name: "",
  debt_type: "loan",
  original_balance: 0,
  current_balance: 0,
  interest_rate: 0,
  minimum_payment: 0,
  due_day: null,
  priority: "medium",
  active: true,
};

const initialGoal: NewSavingsGoal = {
  name: "",
  target_amount: 0,
  current_amount: 0,
  target_date: null,
  monthly_contribution: 0,
  priority: "medium",
  active: true,
};

const initialAlias: NewAccountImportAlias = {
  account_id: 0,
  institution: "",
  alias_type: "filename_contains",
  alias_value: "",
  priority: 100,
  active: true,
};

const initialRule: NewTransactionImportRule = {
  name: "",
  merchant_contains: "",
  description_contains: "",
  amount_min: null,
  amount_max: null,
  account_id: null,
  category_id: null,
  transaction_type: "expense",
  notes: "",
  active: true,
};

function money(value: number, currency = "USD") {
  return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(value);
}

function includesText(value: string | null | undefined, query: string) {
  return (value ?? "").toLowerCase().includes(query.toLowerCase());
}

function asNullableNumber(value: string) {
  return value ? Number(value) : null;
}

export default function FinanceSection() {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const [view, setView] = useState<FinanceView>("overview");
  const [month, setMonth] = useState(currentMonth);
  const [dashboard, setDashboard] = useState<FinanceDashboardSummary | null>(null);
  const [accounts, setAccounts] = useState<FinancialAccount[]>([]);
  const [categories, setCategories] = useState<TransactionCategory[]>([]);
  const [transactions, setTransactions] = useState<FinanceTransaction[]>([]);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [bills, setBills] = useState<Bill[]>([]);
  const [debts, setDebts] = useState<Debt[]>([]);
  const [goals, setGoals] = useState<SavingsGoal[]>([]);
  const [importStatus, setImportStatus] = useState<FinanceImportStatus | null>(null);
  const [importSettings, setImportSettings] = useState<FinanceImportSettings | null>(null);
  const [importRuns, setImportRuns] = useState<FinanceImportRun[]>([]);
  const [reviewRows, setReviewRows] = useState<FinanceImportReviewRows>({ raw_transactions: [], statement_transactions: [] });
  const [statements, setStatements] = useState<FinancialStatement[]>([]);
  const [importRules, setImportRules] = useState<TransactionImportRule[]>([]);
  const [aliases, setAliases] = useState<AccountImportAlias[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [selectedRunRows, setSelectedRunRows] = useState<FinanceImportRunRows | null>(null);
  const [selectedStatementId, setSelectedStatementId] = useState<number | null>(null);
  const [selectedStatementRows, setSelectedStatementRows] = useState<StatementTransactionRaw[]>([]);
  const [selectedRawIds, setSelectedRawIds] = useState<number[]>([]);
  const [selectedStatementIds, setSelectedStatementIds] = useState<number[]>([]);
  const [openReviewRow, setOpenReviewRow] = useState<OpenReviewRow | null>(null);
  const [reviewDrawerDirty, setReviewDrawerDirty] = useState(false);
  const [mappingAccountByRun, setMappingAccountByRun] = useState<Record<number, string>>({});
  const [reviewAccountFilter, setReviewAccountFilter] = useState("");
  const [reviewTypeFilter, setReviewTypeFilter] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadAccountId, setUploadAccountId] = useState("");
  const uploadFileInputRef = useRef<HTMLInputElement | null>(null);
  const [transactionQuery, setTransactionQuery] = useState("");
  const [transactionStatusFilter, setTransactionStatusFilter] = useState("");
  const [transactionAccountFilter, setTransactionAccountFilter] = useState("");
  const [transactionSort, setTransactionSort] = useState("date-desc");
  const [transactionPage, setTransactionPage] = useState(1);
  const [importQuery, setImportQuery] = useState("");
  const [importStatusFilter, setImportStatusFilter] = useState("");
  const [importSort, setImportSort] = useState("started-desc");
  const [importPage, setImportPage] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [accountForm, setAccountForm] = useState<NewFinancialAccount>(initialAccount);
  const [categoryForm, setCategoryForm] = useState<NewTransactionCategory>(initialCategory);
  const [transactionForm, setTransactionForm] = useState<NewFinanceTransaction>(initialTransaction);
  const [budgetForm, setBudgetForm] = useState<NewBudget>(initialBudget);
  const [billForm, setBillForm] = useState<NewBill>(initialBill);
  const [debtForm, setDebtForm] = useState<NewDebt>(initialDebt);
  const [goalForm, setGoalForm] = useState<NewSavingsGoal>(initialGoal);
  const [aliasForm, setAliasForm] = useState<NewAccountImportAlias>(initialAlias);
  const [ruleForm, setRuleForm] = useState<NewTransactionImportRule>(initialRule);

  const [editingAccountId, setEditingAccountId] = useState<number | null>(null);
  const [editingCategoryId, setEditingCategoryId] = useState<number | null>(null);
  const [editingTransactionId, setEditingTransactionId] = useState<number | null>(null);
  const [editingBudgetId, setEditingBudgetId] = useState<number | null>(null);
  const [editingBillId, setEditingBillId] = useState<number | null>(null);
  const [editingDebtId, setEditingDebtId] = useState<number | null>(null);
  const [editingGoalId, setEditingGoalId] = useState<number | null>(null);
  const [editingAliasId, setEditingAliasId] = useState<number | null>(null);
  const [editingRuleId, setEditingRuleId] = useState<number | null>(null);

  async function loadFinance() {
    setIsLoading(true);
    setError(null);

    try {
      const [
        summary,
        accountList,
        categoryList,
        transactionList,
        budgetList,
        billList,
        debtList,
        goalList,
        statusSummary,
        settingsSummary,
        runList,
        reviewList,
        statementList,
        ruleList,
        aliasList,
      ] = await Promise.all([
        getFinanceDashboard(month),
        getFinancialAccounts(),
        getTransactionCategories(),
        getFinanceTransactions(),
        getBudgets(),
        getBills(),
        getDebts(),
        getSavingsGoals(),
        getFinanceImportStatus(),
        getFinanceImportSettings(),
        getFinanceImportRuns(),
        getFinanceImportReviewRows(),
        getFinancialStatements(),
        getTransactionImportRules(),
        getAccountImportAliases(),
      ]);
      setDashboard(summary);
      setAccounts(accountList);
      setCategories(categoryList);
      setTransactions(transactionList);
      setBudgets(budgetList);
      setBills(billList);
      setDebts(debtList);
      setGoals(goalList);
      setImportStatus(statusSummary);
      setImportSettings(settingsSummary);
      setImportRuns(runList);
      setReviewRows(reviewList);
      setStatements(statementList);
      setImportRules(ruleList);
      setAliases(aliasList);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load finance data"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadFinance();
  }, [month]);

  function categoryName(categoryId: number | null) {
    return categories.find((category) => category.id === categoryId)?.name ?? "Uncategorized";
  }

  function accountName(accountId: number | null) {
    return accounts.find((account) => account.id === accountId)?.name ?? "No account";
  }

  function showMessage(nextMessage: string) {
    setError(null);
    setMessage(nextMessage);
  }

  function uploadAccountOptions() {
    const preferred = ["TD Chequing", "TD Infinite Visa", "TD USD Visa", "American Express"];
    return [...accounts]
      .filter((account) => account.active)
      .sort((left, right) => {
        const leftIndex = preferred.indexOf(left.name);
        const rightIndex = preferred.indexOf(right.name);
        return (leftIndex === -1 ? 99 : leftIndex) - (rightIndex === -1 ? 99 : rightIndex) || left.name.localeCompare(right.name);
      });
  }

  async function saveAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingAccountId);
      editingAccountId ? await updateFinancialAccount(editingAccountId, accountForm) : await createFinancialAccount(accountForm);
      setAccountForm(initialAccount);
      setEditingAccountId(null);
      await loadFinance();
      showMessage(isEditing ? "Account updated." : "Account created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save account"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingCategoryId);
      editingCategoryId ? await updateTransactionCategory(editingCategoryId, categoryForm) : await createTransactionCategory(categoryForm);
      setCategoryForm(initialCategory);
      setEditingCategoryId(null);
      await loadFinance();
      showMessage(isEditing ? "Category updated." : "Category created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save category"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingTransactionId);
      editingTransactionId ? await updateFinanceTransaction(editingTransactionId, transactionForm) : await createFinanceTransaction(transactionForm);
      setTransactionForm(initialTransaction);
      setEditingTransactionId(null);
      await loadFinance();
      showMessage(isEditing ? "Transaction updated." : "Transaction created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save transaction"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveBudget(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingBudgetId);
      editingBudgetId ? await updateBudget(editingBudgetId, budgetForm) : await createBudget(budgetForm);
      setBudgetForm(initialBudget);
      setEditingBudgetId(null);
      await loadFinance();
      showMessage(isEditing ? "Budget updated." : "Budget created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save budget"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveBill(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingBillId);
      editingBillId ? await updateBill(editingBillId, billForm) : await createBill(billForm);
      setBillForm(initialBill);
      setEditingBillId(null);
      await loadFinance();
      showMessage(isEditing ? "Bill updated." : "Bill created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save bill"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveDebt(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingDebtId);
      editingDebtId ? await updateDebt(editingDebtId, debtForm) : await createDebt(debtForm);
      setDebtForm(initialDebt);
      setEditingDebtId(null);
      await loadFinance();
      showMessage(isEditing ? "Debt updated." : "Debt created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save debt"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveGoal(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingGoalId);
      editingGoalId ? await updateSavingsGoal(editingGoalId, goalForm) : await createSavingsGoal(goalForm);
      setGoalForm(initialGoal);
      setEditingGoalId(null);
      await loadFinance();
      showMessage(isEditing ? "Savings goal updated." : "Savings goal created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save savings goal"));
    } finally {
      setIsSaving(false);
    }
  }

  async function runScanNow() {
    setIsSaving(true);
    try {
      await scanFinanceImports();
      await loadFinance();
      showMessage("Finance inbox scan finished.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to scan finance inbox"));
    } finally {
      setIsSaving(false);
    }
  }

  async function openInbox() {
    try {
      const result = await openFinanceInbox();
      if (!result.opened) {
        setError(result.error ? `${result.error} (${result.path})` : `Inbox folder: ${result.path}`);
        setMessage(null);
      } else {
        showMessage("Finance inbox opened.");
      }
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to open finance inbox"));
    }
  }

  async function uploadImportFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!uploadFile) {
      setMessage(null);
      setError("Choose a CSV, OFX, QFX, or PDF file before importing. I opened the file picker for you.");
      uploadFileInputRef.current?.click();
      return;
    }
    setIsSaving(true);
    try {
      const accountId = uploadAccountId ? Number(uploadAccountId) : null;
      const run = await uploadFinanceImportFile(uploadFile, accountId, accountId ? "selected" : "auto");
      setUploadFile(null);
      setUploadAccountId("");
      if (uploadFileInputRef.current) {
        uploadFileInputRef.current.value = "";
      }
      setSelectedRunId(run.id);
      setImportRuns((runs) => [run, ...runs]);
      await loadFinance();
      setSelectedRunRows(await getFinanceImportRunRows(run.id));
      showMessage(`Uploaded ${uploadFile.name}. Review import run ${run.id} before approving rows.`);
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to upload finance file"));
    } finally {
      setIsSaving(false);
    }
  }

  async function cleanupImports() {
    const confirmed = await confirm({
      title: "Clean up finance import archive?",
      description: "Only files matching the configured archive retention rules are cleaned up. Current transactions and reviewed import rows are not deleted.",
      confirmLabel: "Run cleanup",
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await cleanupFinanceImports();
      await loadFinance();
      showMessage("Finance import archive cleanup finished.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to clean up archive"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveImportSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!importSettings) return;
    setIsSaving(true);
    try {
      const updated = await updateFinanceImportSettings({
        default_watch_folder: importSettings.default_watch_folder,
        watcher_enabled: importSettings.watcher_enabled,
        auto_import_csv: importSettings.auto_import_csv,
        auto_import_ofx_qfx: importSettings.auto_import_ofx_qfx,
        auto_import_pdf: importSettings.auto_import_pdf,
        require_review_for_pdf: importSettings.require_review_for_pdf,
        archive_retention_days: importSettings.archive_retention_days,
        pdf_retention_days: importSettings.pdf_retention_days,
        failed_file_retention_days: importSettings.failed_file_retention_days,
        duplicate_file_retention_days: importSettings.duplicate_file_retention_days,
      });
      setImportSettings(updated);
      await loadFinance();
      showMessage("Finance import settings saved.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save import settings"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveAlias(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!aliasForm.account_id) {
      setError("Choose an account for the alias.");
      return;
    }
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingAliasId);
      editingAliasId ? await updateAccountImportAlias(editingAliasId, aliasForm) : await createAccountImportAlias(aliasForm);
      setAliasForm(initialAlias);
      setEditingAliasId(null);
      await loadFinance();
      showMessage(isEditing ? "Account alias updated." : "Account alias created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save account alias"));
    } finally {
      setIsSaving(false);
    }
  }

  async function mapRunToAccount(runId: number) {
    const accountId = Number(mappingAccountByRun[runId]);
    if (!accountId) {
      setError("Choose an account to map this import.");
      return;
    }
    setIsSaving(true);
    setError(null);
    try {
      const run = await mapFinanceImportRunAccount(runId, accountId);
      await loadFinance();
      setSelectedRunRows(await getFinanceImportRunRows(run.id));
      showMessage(`Import run mapped to ${accountName(accountId)}.`);
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to map import run"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveImportRule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const isEditing = Boolean(editingRuleId);
      editingRuleId ? await updateTransactionImportRule(editingRuleId, ruleForm) : await createTransactionImportRule(ruleForm);
      setRuleForm(initialRule);
      setEditingRuleId(null);
      await loadFinance();
      showMessage(isEditing ? "Import rule updated." : "Import rule created.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to save import rule"));
    } finally {
      setIsSaving(false);
    }
  }

  async function applyRule(ruleId: number) {
    setIsSaving(true);
    try {
      await applyTransactionImportRule(ruleId);
      await loadFinance();
      showMessage("Import rule applied to matching rows.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to apply import rule"));
    } finally {
      setIsSaving(false);
    }
  }

  async function approveRawRow(rawId: number) {
    try {
      await approveImportedTransactionRaw(rawId);
      await loadFinance();
      showMessage("Import row approved.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to approve row"));
      throw caught;
    }
  }

  async function patchRawRow(rawId: number, update: ImportedTransactionRawUpdate) {
    try {
      await updateImportedTransactionRaw(rawId, update);
      await loadFinance();
      showMessage("Import row updated.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to update row"));
      throw caught;
    }
  }

  async function excludeRawRow(rawId: number) {
    try {
      await excludeImportedTransactionRaw(rawId);
      await loadFinance();
      showMessage("Import row excluded.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to exclude row"));
      throw caught;
    }
  }

  async function patchStatementRow(rawId: number, update: StatementTransactionRawUpdate) {
    try {
      await updateStatementTransactionRaw(rawId, update);
      await loadFinance();
      if (selectedStatementId) {
        setSelectedStatementRows(await getStatementTransactions(selectedStatementId));
      }
      showMessage("Statement row updated.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to update statement row"));
      throw caught;
    }
  }

  async function approveStatementRow(rawId: number) {
    try {
      await approveStatementTransactionRaw(rawId);
      await loadFinance();
      if (selectedStatementId) {
        setSelectedStatementRows(await getStatementTransactions(selectedStatementId));
      }
      showMessage("Statement row approved.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to approve statement row"));
      throw caught;
    }
  }

  async function excludeStatementRow(rawId: number) {
    try {
      await excludeStatementTransactionRaw(rawId);
      await loadFinance();
      if (selectedStatementId) {
        setSelectedStatementRows(await getStatementTransactions(selectedStatementId));
      }
      showMessage("Statement row excluded.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to exclude statement row"));
      throw caught;
    }
  }

  async function bulkApproveRows() {
    const totalSelected = selectedRawIds.length + selectedStatementIds.length;
    if (totalSelected === 0) return;
    const confirmed = await confirm({
      title: `Approve ${totalSelected} selected import row${totalSelected === 1 ? "" : "s"}?`,
      description: "Approved rows become finance transactions. You can still edit the transactions afterward.",
      confirmLabel: "Approve rows",
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      const summaries: BulkActionSummary[] = [];
      if (selectedRawIds.length) summaries.push(await bulkApproveImportedTransactionRows(selectedRawIds));
      if (selectedStatementIds.length) summaries.push(await bulkApproveStatementTransactionRows(selectedStatementIds));
      const approved = summaries.reduce((total, summary) => total + summary.resolved, 0);
      const failed = summaries.reduce((total, summary) => total + summary.failed.length, 0);
      setSelectedRawIds([]);
      setSelectedStatementIds([]);
      await loadFinance();
      if (selectedStatementId) {
        setSelectedStatementRows(await getStatementTransactions(selectedStatementId));
      }
      showMessage(`${approved} import row${approved === 1 ? "" : "s"} approved.${failed ? ` ${failed} could not be updated.` : ""}`);
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to approve selected rows"));
    } finally {
      setIsSaving(false);
    }
  }

  async function bulkExcludeRows() {
    const totalSelected = selectedRawIds.length + selectedStatementIds.length;
    if (totalSelected === 0) return;
    const confirmed = await confirm({
      title: "Exclude selected import rows?",
      description: `${totalSelected} selected row${totalSelected === 1 ? "" : "s"} will be marked excluded and will not become transactions unless you review them again later.`,
      confirmLabel: "Exclude rows",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      const summaries: BulkActionSummary[] = [];
      if (selectedRawIds.length) summaries.push(await bulkExcludeImportedTransactionRows(selectedRawIds));
      if (selectedStatementIds.length) summaries.push(await bulkExcludeStatementTransactionRows(selectedStatementIds));
      const excluded = summaries.reduce((total, summary) => total + summary.resolved, 0);
      const failed = summaries.reduce((total, summary) => total + summary.failed.length, 0);
      setSelectedRawIds([]);
      setSelectedStatementIds([]);
      await loadFinance();
      if (selectedStatementId) {
        setSelectedStatementRows(await getStatementTransactions(selectedStatementId));
      }
      showMessage(`${excluded} import row${excluded === 1 ? "" : "s"} excluded.${failed ? ` ${failed} could not be updated.` : ""}`);
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to exclude selected rows"));
    } finally {
      setIsSaving(false);
    }
  }

  async function selectImportRun(runId: number) {
    setSelectedRunId(runId);
    setSelectedRunRows(await getFinanceImportRunRows(runId));
  }

  async function selectStatement(statementId: number) {
    setSelectedStatementId(statementId);
    setSelectedStatementRows(await getStatementTransactions(statementId));
  }

  async function approveStatementImport(statementId: number) {
    setIsSaving(true);
    try {
      await approveFinancialStatement(statementId);
      await loadFinance();
      await selectStatement(statementId);
      showMessage("Statement approved.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to approve statement"));
    } finally {
      setIsSaving(false);
    }
  }

  async function rejectStatementImport(statementId: number) {
    const confirmed = await confirm({
      title: "Reject this statement import?",
      description: "The statement will be marked rejected. Existing account data and transactions outside this import are not deleted.",
      confirmLabel: "Reject statement",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await rejectFinancialStatement(statementId);
      await loadFinance();
      await selectStatement(statementId);
      showMessage("Statement rejected.");
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Unable to reject statement"));
    } finally {
      setIsSaving(false);
    }
  }

  function toggleRawSelection(rawId: number) {
    setSelectedRawIds((current) => (current.includes(rawId) ? current.filter((id) => id !== rawId) : [...current, rawId]));
  }

  function toggleStatementSelection(rawId: number) {
    setSelectedStatementIds((current) => (current.includes(rawId) ? current.filter((id) => id !== rawId) : [...current, rawId]));
  }

  async function requestOpenReviewRow(next: OpenReviewRow) {
    if (openReviewRow?.type === next.type && openReviewRow.id === next.id) return;
    if (reviewDrawerDirty) {
      const confirmed = await confirm({
        title: "Unsaved row edits",
        description: "This row has edits that have not been saved yet. Save them in the drawer first, or discard them and open the other row.",
        confirmLabel: "Discard and switch",
        cancelLabel: "Keep editing",
        destructive: true,
      });
      if (!confirmed) return;
    }
    setReviewDrawerDirty(false);
    setOpenReviewRow(next);
  }

  async function requestCloseReviewRow() {
    if (reviewDrawerDirty) {
      const confirmed = await confirm({
        title: "Discard unsaved row edits?",
        description: "Cancel closes the drawer and drops the local edits you have not saved.",
        confirmLabel: "Discard edits",
        cancelLabel: "Keep editing",
        destructive: true,
      });
      if (!confirmed) return;
    }
    setReviewDrawerDirty(false);
    setOpenReviewRow(null);
  }

  function closeSavedReviewRow() {
    setReviewDrawerDirty(false);
    setOpenReviewRow(null);
  }

  async function confirmUnsavedReviewAction(actionLabel: string) {
    return confirm({
      title: "You have unsaved edits",
      description: `${actionLabel} anyway? Your edits will be saved first.`,
      confirmLabel: `${actionLabel} and save`,
      cancelLabel: "Keep editing",
    });
  }

  const filteredRawRows = reviewRows.raw_transactions.filter((row) => {
    const accountMatches = reviewAccountFilter ? String(row.account_id ?? "") === reviewAccountFilter : true;
    const typeMatches = reviewTypeFilter ? row.parsed_transaction_type === reviewTypeFilter : true;
    return accountMatches && typeMatches;
  });
  const filteredStatementRows = reviewRows.statement_transactions.filter((row) => {
    const typeMatches = reviewTypeFilter ? row.parsed_type === reviewTypeFilter : true;
    return typeMatches;
  });
  const failedRuns = importRuns.filter((run) => run.status === "failed");
  const unmappedRuns = importRuns.filter((run) => run.status === "needs_mapping");
  const selectedRun = selectedRunId ? importRuns.find((run) => run.id === selectedRunId) ?? null : null;
  const openRawReviewRow = openReviewRow?.type === "raw" ? reviewRows.raw_transactions.find((row) => row.id === openReviewRow.id) ?? null : null;
  const openStatementReviewRow = openReviewRow?.type === "statement" ? reviewRows.statement_transactions.find((row) => row.id === openReviewRow.id) ?? null : null;
  const transactionPageSize = 20;
  const importPageSize = 12;

  function transactionDisplayStatus(transaction: FinanceTransaction) {
    if (transaction.pending) return "pending";
    if (!transaction.reviewed) return "needs_review";
    if (transaction.is_recurring) return "recurring";
    return "reviewed";
  }

  const filteredTransactions = useMemo(() => {
    const filtered = transactions.filter((transaction) => {
      const status = transactionDisplayStatus(transaction);
      const queryMatches = transactionQuery
        ? includesText(transaction.description, transactionQuery) ||
          includesText(transaction.merchant, transactionQuery) ||
          includesText(transaction.notes, transactionQuery) ||
          includesText(accountName(transaction.account_id), transactionQuery) ||
          includesText(categoryName(transaction.category_id), transactionQuery)
        : true;
      const statusMatches = transactionStatusFilter ? status === transactionStatusFilter : true;
      const accountMatches = transactionAccountFilter ? String(transaction.account_id ?? "") === transactionAccountFilter : true;
      return queryMatches && statusMatches && accountMatches;
    });

    return [...filtered].sort((left, right) => {
      if (transactionSort === "date-asc") return left.date.localeCompare(right.date);
      if (transactionSort === "amount-desc") return Math.abs(right.amount) - Math.abs(left.amount);
      if (transactionSort === "amount-asc") return Math.abs(left.amount) - Math.abs(right.amount);
      if (transactionSort === "merchant-asc") return (left.merchant ?? left.description).localeCompare(right.merchant ?? right.description);
      return right.date.localeCompare(left.date);
    });
  }, [transactions, transactionQuery, transactionStatusFilter, transactionAccountFilter, transactionSort, accounts, categories]);

  const transactionSafePage = Math.min(transactionPage, Math.max(1, Math.ceil(filteredTransactions.length / transactionPageSize)));
  const pagedTransactions = paginate(filteredTransactions, transactionSafePage, transactionPageSize);

  const filteredImportRuns = useMemo(() => {
    const filtered = importRuns.filter((run) => {
      const queryMatches = importQuery
        ? includesText(run.original_filename, importQuery) ||
          includesText(run.selected_account_name, importQuery) ||
          includesText(run.detected_account_name, importQuery) ||
          includesText(accountName(run.final_account_id), importQuery) ||
          includesText(run.error_message, importQuery)
        : true;
      const statusMatches = importStatusFilter ? run.status === importStatusFilter : true;
      return queryMatches && statusMatches;
    });

    return [...filtered].sort((left, right) => {
      if (importSort === "started-asc") return left.started_at.localeCompare(right.started_at);
      if (importSort === "status") return left.status.localeCompare(right.status);
      if (importSort === "review-desc") return right.rows_needing_review - left.rows_needing_review;
      if (importSort === "filename") return left.original_filename.localeCompare(right.original_filename);
      return right.started_at.localeCompare(left.started_at);
    });
  }, [importRuns, importQuery, importStatusFilter, importSort, accounts]);

  const importSafePage = Math.min(importPage, Math.max(1, Math.ceil(filteredImportRuns.length / importPageSize)));
  const pagedImportRuns = paginate(filteredImportRuns, importSafePage, importPageSize);

  return (
    <section className="grid gap-6">
      {confirmationDialog}
      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Finance Overview</h2>
            <p className="mt-1 text-sm text-stone-500">Manual local tracking. No syncing or external APIs.</p>
          </div>
          <label className="grid gap-2 text-sm font-medium text-slate-700">
            Month
            <input type="month" className={inputClass} value={month} onChange={(event) => setMonth(event.target.value)} />
          </label>
        </div>

        <nav className="mt-5 flex flex-wrap gap-2">
          {[
            ["overview", "Overview"],
            ["accounts", "Accounts"],
            ["transactions", "Transactions"],
            ["budget", "Budget"],
            ["bills", "Bills"],
            ["debts", "Debts"],
            ["goals", "Goals"],
            ["imports", "Imports"],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`rounded-md px-3 py-2 text-sm font-semibold transition ${
                view === value ? "bg-cyan-800 text-white" : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => setView(value as FinanceView)}
            >
              {label}
            </button>
          ))}
        </nav>
      </section>

      {error ? <ErrorState title="Finance could not refresh" message={error} actions={<RetryButton onRetry={() => void loadFinance()} isLoading={isLoading} />} /> : null}
      {message && !error ? (
        <div className="inline-flex w-fit items-center gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm text-emerald-900" role="status" aria-live="polite">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          {message}
        </div>
      ) : null}

      {view === "overview" ? (
        <section className="grid gap-6">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
            {[
              ["Cash", dashboard?.total_cash_balance ?? 0],
              ["Debt", dashboard?.total_debt_balance ?? 0],
              ["Net worth", dashboard?.net_worth ?? 0],
              ["Income", dashboard?.monthly_income ?? 0],
              ["Expenses", dashboard?.monthly_expenses ?? 0],
              ["Surplus", dashboard?.monthly_surplus ?? 0],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-stone-200 bg-white px-4 py-3 shadow-sm">
                <p className="text-sm text-stone-500">{label}</p>
                <p className="mt-1 text-xl font-semibold">{money(Number(value))}</p>
              </div>
            ))}
          </div>

          <ModuleInsightsPanel sourceModule="finance" title="Finance Insights" />

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Upcoming Bills">
              <SimpleList
                empty="No upcoming bills for this month."
                rows={(dashboard?.upcoming_bills ?? []).map((bill) => ({
                  key: String(bill.id),
                  title: bill.name,
                  meta: `${bill.due_date} · ${money(bill.amount)}${bill.autopay ? " · autopay" : ""}`,
                }))}
              />
            </Panel>

            <Panel title="Import Health">
              <SimpleList
                empty="No import activity yet."
                rows={[
                  { key: "latest", title: "Latest successful import", meta: dashboard?.latest_successful_import_date ?? "Never" },
                  { key: "review", title: "Rows needing review", meta: String(dashboard?.raw_rows_needing_review ?? 0) },
                  { key: "failed", title: "Import hiccups", meta: String(dashboard?.failed_imports ?? 0) },
                  { key: "uncategorized", title: "Uncategorized imported transactions", meta: String(dashboard?.uncategorized_imported_transactions ?? 0) },
                ]}
              />
            </Panel>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Account Import Recency">
              <SimpleList
                empty="No account imports yet."
                rows={[
                  { key: "td-chequing", title: "TD Chequing", meta: dashboard?.latest_td_chequing_import_date ?? "Not imported in this app yet" },
                  { key: "td-infinite", title: "TD Infinite Visa", meta: dashboard?.latest_td_infinite_import_date ?? "Not imported in this app yet" },
                  { key: "td-usd", title: "TD USD Visa", meta: dashboard?.latest_td_usd_visa_import_date ?? "Not imported in this app yet" },
                  {
                    key: "amex",
                    title: "American Express",
                    meta: `${dashboard?.latest_amex_import_date ?? "Not imported in this app yet"}${
                      dashboard?.last_amex_payment_due_date ? ` · due ${dashboard.last_amex_payment_due_date}` : ""
                    }${dashboard?.last_amex_statement_balance ? ` · ${money(dashboard.last_amex_statement_balance, "CAD")}` : ""}`,
                  },
                ]}
              />
            </Panel>

            <Panel title="Savings Goals">
              <SimpleList
                empty="No savings goals yet."
                rows={(dashboard?.savings_goal_progress ?? []).map((goal) => ({
                  key: String(goal.id),
                  title: goal.name,
                  meta: `${money(goal.current_amount)} of ${money(goal.target_amount)} · ${goal.progress_percent}%`,
                }))}
              />
            </Panel>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Budget vs Actual">
              <DataRows
                empty="No budget data yet."
                rows={(dashboard?.budget_vs_actual ?? []).map((row) => ({
                  key: `${row.category_id ?? "none"}`,
                  cells: [row.category_name, money(row.budgeted_amount), money(row.actual_amount), money(row.remaining_amount)],
                }))}
              />
            </Panel>

            <Panel title="Debt Summary">
              <SimpleList
                empty="No debts tracked."
                rows={debts.map((debt) => ({
                  key: String(debt.id),
                  title: debt.name,
                  meta: `${money(debt.current_balance)} · min ${money(debt.minimum_payment)} · ${debt.interest_rate}%`,
                }))}
              />
            </Panel>
          </div>
        </section>
      ) : null}

      {view === "accounts" ? (
        <section className="grid gap-6 lg:grid-cols-[360px_1fr]">
          <Panel title={editingAccountId ? "Edit Account" : "Create Account"}>
            <form onSubmit={saveAccount} className="grid gap-3">
              <FormField id="finance-account-name" label="Account name" required helperText="Use the name you expect to see in imports and reports.">
                <input id="finance-account-name" aria-describedby={fieldDescribedBy("finance-account-name", "Use the name you expect to see in imports and reports.")} className={inputClass} placeholder="Example: TD Chequing" value={accountForm.name} onChange={(event) => setAccountForm({ ...accountForm, name: event.target.value })} />
              </FormField>
              <FormField id="finance-account-type" label="Account type" helperText="Used for grouping balances and finance summaries.">
                <select id="finance-account-type" aria-describedby={fieldDescribedBy("finance-account-type", "Used for grouping balances and finance summaries.")} className={inputClass} value={accountForm.account_type} onChange={(event) => setAccountForm({ ...accountForm, account_type: event.target.value })}>
                  {["checking", "savings", "credit_card", "cash", "investment", "loan", "other"].map((type) => <option key={type} value={type}>{type.replace("_", " ")}</option>)}
                </select>
              </FormField>
              <FormField id="finance-account-institution" label="Institution" optional helperText="Bank or issuer name. This also helps imports and aliases make sense later.">
                <input id="finance-account-institution" aria-describedby={fieldDescribedBy("finance-account-institution", "Bank or issuer name. This also helps imports and aliases make sense later.")} className={inputClass} placeholder="Example: TD" value={accountForm.institution ?? ""} onChange={(event) => setAccountForm({ ...accountForm, institution: event.target.value })} />
              </FormField>
              <FormField id="finance-account-balance" label="Current balance" helperText="Optional manual balance used in overview totals.">
                <input id="finance-account-balance" aria-describedby={fieldDescribedBy("finance-account-balance", "Optional manual balance used in overview totals.")} className={inputClass} type="number" step="0.01" value={accountForm.balance} onChange={(event) => setAccountForm({ ...accountForm, balance: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-account-currency" label="Currency" helperText="Keep TD USD Visa as USD. The app does not silently convert currencies.">
                <input id="finance-account-currency" aria-describedby={fieldDescribedBy("finance-account-currency", "Keep TD USD Visa as USD. The app does not silently convert currencies.")} className={inputClass} placeholder="USD" value={accountForm.currency} onChange={(event) => setAccountForm({ ...accountForm, currency: event.target.value })} />
              </FormField>
              <FormField id="finance-account-source" label="Source" helperText="Use manual unless this account comes from a specific import source.">
                <input id="finance-account-source" aria-describedby={fieldDescribedBy("finance-account-source", "Use manual unless this account comes from a specific import source.")} className={inputClass} placeholder="manual" value={accountForm.source} onChange={(event) => setAccountForm({ ...accountForm, source: event.target.value })} />
              </FormField>
              <Checkbox label="Include in net worth" checked={accountForm.include_in_net_worth} onChange={(checked) => setAccountForm({ ...accountForm, include_in_net_worth: checked })} />
              <Checkbox label="Active" checked={accountForm.active} onChange={(checked) => setAccountForm({ ...accountForm, active: checked })} />
              <SaveButton isSaving={isSaving} label={editingAccountId ? "Save account" : "Create account"} />
            </form>
          </Panel>
          <Panel title="Accounts">
            <SimpleList
              empty="No accounts yet."
              rows={accounts.map((account) => ({
                key: String(account.id),
                title: account.name,
                meta: `${account.account_type} · ${money(account.balance, account.currency)} · ${account.source} · ${account.active ? "active" : "inactive"}`,
                action: () => {
                  setEditingAccountId(account.id);
                  setAccountForm({ ...account });
                },
              }))}
            />
          </Panel>
        </section>
      ) : null}

      {view === "transactions" ? (
        <section className="grid gap-6 lg:grid-cols-[420px_1fr]">
          <Panel title={editingTransactionId ? "Edit Transaction" : "Create Transaction"}>
            <form onSubmit={saveTransaction} className="grid gap-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField id="finance-transaction-date" label="Transaction date" required helperText="The date shown in reports and budgets.">
                  <input id="finance-transaction-date" aria-describedby={fieldDescribedBy("finance-transaction-date", "The date shown in reports and budgets.")} className={inputClass} type="date" value={transactionForm.date} onChange={(event) => setTransactionForm({ ...transactionForm, date: event.target.value })} />
                </FormField>
                <FormField id="finance-transaction-posted-date" label="Posted date" optional helperText="Use this when your bank posts the transaction later than the purchase date.">
                  <input id="finance-transaction-posted-date" aria-describedby={fieldDescribedBy("finance-transaction-posted-date", "Use this when your bank posts the transaction later than the purchase date.")} className={inputClass} type="date" value={transactionForm.posted_date ?? ""} onChange={(event) => setTransactionForm({ ...transactionForm, posted_date: event.target.value || null })} />
                </FormField>
              </div>
              <FormField id="finance-transaction-description" label="Description" required helperText="What appears on the statement or what you want to remember.">
                <input id="finance-transaction-description" aria-describedby={fieldDescribedBy("finance-transaction-description", "What appears on the statement or what you want to remember.")} className={inputClass} placeholder="Example: Grocery run" value={transactionForm.description} onChange={(event) => setTransactionForm({ ...transactionForm, description: event.target.value })} />
              </FormField>
              <FormField id="finance-transaction-merchant" label="Merchant" optional helperText="Useful for search, recurring rules, and category rules.">
                <input id="finance-transaction-merchant" aria-describedby={fieldDescribedBy("finance-transaction-merchant", "Useful for search, recurring rules, and category rules.")} className={inputClass} placeholder="Example: Loblaws" value={transactionForm.merchant ?? ""} onChange={(event) => setTransactionForm({ ...transactionForm, merchant: event.target.value })} />
              </FormField>
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField id="finance-transaction-amount" label="Amount" required helperText="Enter the statement amount. Do not convert currencies here.">
                  <input id="finance-transaction-amount" aria-describedby={fieldDescribedBy("finance-transaction-amount", "Enter the statement amount. Do not convert currencies here.")} className={inputClass} type="number" step="0.01" value={transactionForm.amount} onChange={(event) => setTransactionForm({ ...transactionForm, amount: Number(event.target.value) })} />
                </FormField>
                <FormField id="finance-transaction-currency" label="Currency" helperText="Use the account currency, for example USD for TD USD Visa.">
                  <input id="finance-transaction-currency" aria-describedby={fieldDescribedBy("finance-transaction-currency", "Use the account currency, for example USD for TD USD Visa.")} className={inputClass} placeholder="USD" value={transactionForm.currency} onChange={(event) => setTransactionForm({ ...transactionForm, currency: event.target.value })} />
                </FormField>
              </div>
              <FormField id="finance-transaction-type" label="Transaction type" helperText="Controls how the transaction appears in summaries.">
                <select id="finance-transaction-type" aria-describedby={fieldDescribedBy("finance-transaction-type", "Controls how the transaction appears in summaries.")} className={inputClass} value={transactionForm.transaction_type} onChange={(event) => setTransactionForm({ ...transactionForm, transaction_type: event.target.value })}>
                  {["expense", "income", "transfer", "payment", "refund", "fee", "interest", "unknown"].map((type) => <option key={type} value={type}>{type}</option>)}
                </select>
              </FormField>
              <FormField id="finance-transaction-account" label="Finance account" helperText="Rows imported from files should use the final resolved account.">
                <select id="finance-transaction-account" aria-describedby={fieldDescribedBy("finance-transaction-account", "Rows imported from files should use the final resolved account.")} className={inputClass} value={transactionForm.account_id ?? ""} onChange={(event) => setTransactionForm({ ...transactionForm, account_id: asNullableNumber(event.target.value) })}>
                  <option value="">No account</option>
                  {accounts.map((account) => <option key={account.id} value={account.id}>{account.name}</option>)}
                </select>
              </FormField>
              <FormField id="finance-transaction-category" label="Category" optional helperText="Uncategorized transactions stay searchable and can be reviewed later.">
                <select id="finance-transaction-category" aria-describedby={fieldDescribedBy("finance-transaction-category", "Uncategorized transactions stay searchable and can be reviewed later.")} className={inputClass} value={transactionForm.category_id ?? ""} onChange={(event) => setTransactionForm({ ...transactionForm, category_id: asNullableNumber(event.target.value) })}>
                  <option value="">Uncategorized</option>
                  {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                </select>
              </FormField>
              <Checkbox label="Recurring" checked={transactionForm.is_recurring} onChange={(checked) => setTransactionForm({ ...transactionForm, is_recurring: checked })} />
              <Checkbox label="Pending" checked={transactionForm.pending} onChange={(checked) => setTransactionForm({ ...transactionForm, pending: checked })} />
              <Checkbox label="Reviewed" checked={transactionForm.reviewed} onChange={(checked) => setTransactionForm({ ...transactionForm, reviewed: checked })} />
              <FormField id="finance-transaction-notes" label="Notes" optional helperText="Private local notes for your own review.">
                <textarea id="finance-transaction-notes" aria-describedby={fieldDescribedBy("finance-transaction-notes", "Private local notes for your own review.")} className={inputClass} placeholder="Example: split with groceries" value={transactionForm.notes ?? ""} onChange={(event) => setTransactionForm({ ...transactionForm, notes: event.target.value })} />
              </FormField>
              <SaveButton isSaving={isSaving} label={editingTransactionId ? "Save transaction" : "Create transaction"} />
            </form>
          </Panel>
          <Panel title="Transactions">
            <DataToolbar
              searchValue={transactionQuery}
              onSearchChange={(value) => {
                setTransactionQuery(value);
                setTransactionPage(1);
              }}
              searchLabel="Search transactions"
              searchPlaceholder="Merchant, description, account, or category"
              filters={[
                {
                  key: "status",
                  label: "Status",
                  value: transactionStatusFilter,
                  onChange: (value) => {
                    setTransactionStatusFilter(value);
                    setTransactionPage(1);
                  },
                  options: [
                    { value: "", label: "All statuses" },
                    { value: "needs_review", label: "Needs review" },
                    { value: "pending", label: "Pending" },
                    { value: "reviewed", label: "Reviewed" },
                    { value: "recurring", label: "Recurring" },
                  ],
                },
                {
                  key: "account",
                  label: "Account",
                  value: transactionAccountFilter,
                  onChange: (value) => {
                    setTransactionAccountFilter(value);
                    setTransactionPage(1);
                  },
                  options: [{ value: "", label: "All accounts" }, ...accounts.map((account) => ({ value: String(account.id), label: account.name }))],
                },
              ]}
              sortValue={transactionSort}
              onSortChange={(value) => {
                setTransactionSort(value);
                setTransactionPage(1);
              }}
              sortOptions={[
                { value: "date-desc", label: "Newest date" },
                { value: "date-asc", label: "Oldest date" },
                { value: "amount-desc", label: "Largest amount" },
                { value: "amount-asc", label: "Smallest amount" },
                { value: "merchant-asc", label: "Merchant A-Z" },
              ]}
              resultCount={filteredTransactions.length}
              totalCount={transactions.length}
            />
            <DataCardList
              emptyTitle="No transactions match these filters."
              emptyDescription="Try clearing filters, uploading a finance export, or creating a manual transaction."
              rows={pagedTransactions.map((transaction) => ({
                id: transaction.id,
                title: transaction.description || transaction.merchant || "Untitled transaction",
                subtitle: `${transaction.date} · ${money(transaction.amount, transaction.currency)}`,
                meta: `${accountName(transaction.account_id)} · ${categoryName(transaction.category_id)} · ${transaction.source}`,
                badges: <StatusBadge status={transactionDisplayStatus(transaction)} />,
                actions: (
                  <button
                    type="button"
                    className={secondaryButtonClass}
                    onClick={() => {
                      setEditingTransactionId(transaction.id);
                      setTransactionForm({ ...transaction });
                    }}
                  >
                    Edit
                  </button>
                ),
              }))}
            />
            <PaginationControls page={transactionSafePage} pageSize={transactionPageSize} totalItems={filteredTransactions.length} onPageChange={setTransactionPage} />
          </Panel>
        </section>
      ) : null}

      {view === "budget" ? (
        <section className="grid gap-6 lg:grid-cols-2">
          <Panel title={editingCategoryId ? "Edit Category" : "Budget Categories"}>
            <form onSubmit={saveCategory} className="grid gap-3">
              <FormField id="finance-category-name" label="Category name" required helperText="Use a clear spending or income category name.">
                <input id="finance-category-name" className={inputClass} placeholder="Example: Groceries" value={categoryForm.name} onChange={(event) => setCategoryForm({ ...categoryForm, name: event.target.value })} />
              </FormField>
              <FormField id="finance-category-parent" label="Parent category" optional helperText="Optional grouping, such as Food or Bills.">
                <input id="finance-category-parent" className={inputClass} placeholder="Example: Food" value={categoryForm.parent_category ?? ""} onChange={(event) => setCategoryForm({ ...categoryForm, parent_category: event.target.value })} />
              </FormField>
              <FormField id="finance-category-type" label="Category type">
                <Select id="finance-category-type" value={categoryForm.category_type} onChange={(value) => setCategoryForm({ ...categoryForm, category_type: value })} options={["expense", "income", "transfer"]} />
              </FormField>
              <FormField id="finance-category-default-budget" label="Default monthly budget" helperText="Used as the starting amount when creating monthly budgets.">
                <input id="finance-category-default-budget" className={inputClass} type="number" step="0.01" value={categoryForm.monthly_budget_default} onChange={(event) => setCategoryForm({ ...categoryForm, monthly_budget_default: Number(event.target.value) })} />
              </FormField>
              <Checkbox label="Active" checked={categoryForm.active} onChange={(checked) => setCategoryForm({ ...categoryForm, active: checked })} />
              <SaveButton isSaving={isSaving} label={editingCategoryId ? "Save category" : "Create category"} />
            </form>
            <SimpleList
              empty="No categories yet."
              rows={categories.map((category) => ({
                key: String(category.id),
                title: category.name,
                meta: `${category.category_type} · default ${money(category.monthly_budget_default)}`,
                action: () => {
                  setEditingCategoryId(category.id);
                  setCategoryForm({ ...category });
                },
              }))}
            />
          </Panel>

          <Panel title={editingBudgetId ? "Edit Monthly Budget" : "Monthly Budgets"}>
            <form onSubmit={saveBudget} className="mb-5 grid gap-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField id="finance-budget-month" label="Month">
                  <input id="finance-budget-month" className={inputClass} type="number" value={budgetForm.month} onChange={(event) => setBudgetForm({ ...budgetForm, month: Number(event.target.value) })} />
                </FormField>
                <FormField id="finance-budget-year" label="Year">
                  <input id="finance-budget-year" className={inputClass} type="number" value={budgetForm.year} onChange={(event) => setBudgetForm({ ...budgetForm, year: Number(event.target.value) })} />
                </FormField>
              </div>
              <FormField id="finance-budget-category" label="Budget category">
                <select id="finance-budget-category" className={inputClass} value={budgetForm.category_id ?? ""} onChange={(event) => setBudgetForm({ ...budgetForm, category_id: asNullableNumber(event.target.value) })}>
                  <option value="">Uncategorized</option>
                  {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                </select>
              </FormField>
              <FormField id="finance-budget-amount" label="Budgeted amount" helperText="Planned amount for this category and month.">
                <input id="finance-budget-amount" className={inputClass} type="number" step="0.01" value={budgetForm.budgeted_amount} onChange={(event) => setBudgetForm({ ...budgetForm, budgeted_amount: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-budget-notes" label="Notes" optional>
                <textarea id="finance-budget-notes" className={inputClass} placeholder="Example: includes Costco trip" value={budgetForm.notes ?? ""} onChange={(event) => setBudgetForm({ ...budgetForm, notes: event.target.value })} />
              </FormField>
              <SaveButton isSaving={isSaving} label={editingBudgetId ? "Save budget" : "Create budget"} />
            </form>
            <SimpleList
              empty="No budgets yet."
              rows={budgets.map((budget) => ({
                key: String(budget.id),
                title: categoryName(budget.category_id),
                meta: `${budget.month}/${budget.year} · ${money(budget.budgeted_amount)}`,
                action: () => {
                  setEditingBudgetId(budget.id);
                  setBudgetForm({ ...budget });
                },
              }))}
            />
          </Panel>
        </section>
      ) : null}

      {view === "bills" ? (
        <CrudPanel
          title={editingBillId ? "Edit Bill" : "Create Bill"}
          form={
            <form onSubmit={saveBill} className="grid gap-3">
              <FormField id="finance-bill-name" label="Bill name" required>
                <input id="finance-bill-name" className={inputClass} placeholder="Example: Amex payment" value={billForm.name} onChange={(event) => setBillForm({ ...billForm, name: event.target.value })} />
              </FormField>
              <FormField id="finance-bill-amount" label="Expected amount" helperText="Use the normal amount if it changes month to month.">
                <input id="finance-bill-amount" className={inputClass} type="number" step="0.01" value={billForm.amount} onChange={(event) => setBillForm({ ...billForm, amount: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-bill-due-day" label="Due day of month" helperText="Day number, for example 15.">
                <input id="finance-bill-due-day" className={inputClass} type="number" value={billForm.due_day} onChange={(event) => setBillForm({ ...billForm, due_day: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-bill-frequency" label="Frequency">
                <input id="finance-bill-frequency" className={inputClass} placeholder="monthly" value={billForm.frequency} onChange={(event) => setBillForm({ ...billForm, frequency: event.target.value })} />
              </FormField>
              <FormField id="finance-bill-reminder-days" label="Reminder days before" helperText="Creates a bill reminder this many days before the due day.">
                <input id="finance-bill-reminder-days" className={inputClass} type="number" value={billForm.reminder_days_before} onChange={(event) => setBillForm({ ...billForm, reminder_days_before: Number(event.target.value) })} />
              </FormField>
              <Checkbox label="Autopay" checked={billForm.autopay} onChange={(checked) => setBillForm({ ...billForm, autopay: checked })} />
              <Checkbox label="Active" checked={billForm.active} onChange={(checked) => setBillForm({ ...billForm, active: checked })} />
              <SaveButton isSaving={isSaving} label={editingBillId ? "Save bill" : "Create bill"} />
            </form>
          }
          listTitle="Bills"
          rows={bills.map((bill) => ({
            key: String(bill.id),
            title: bill.name,
            meta: `Due day ${bill.due_day} · ${money(bill.amount)} · reminder ${bill.reminder_days_before}d`,
            action: () => {
              setEditingBillId(bill.id);
              setBillForm({ ...bill });
            },
          }))}
        />
      ) : null}

      {view === "debts" ? (
        <CrudPanel
          title={editingDebtId ? "Edit Debt" : "Create Debt"}
          form={
            <form onSubmit={saveDebt} className="grid gap-3">
              <FormField id="finance-debt-name" label="Debt name" required>
                <input id="finance-debt-name" className={inputClass} placeholder="Example: Student loan" value={debtForm.name} onChange={(event) => setDebtForm({ ...debtForm, name: event.target.value })} />
              </FormField>
              <FormField id="finance-debt-type" label="Debt type">
                <input id="finance-debt-type" className={inputClass} placeholder="Example: loan" value={debtForm.debt_type} onChange={(event) => setDebtForm({ ...debtForm, debt_type: event.target.value })} />
              </FormField>
              <FormField id="finance-debt-original-balance" label="Original balance">
                <input id="finance-debt-original-balance" className={inputClass} type="number" step="0.01" value={debtForm.original_balance} onChange={(event) => setDebtForm({ ...debtForm, original_balance: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-debt-current-balance" label="Current balance">
                <input id="finance-debt-current-balance" className={inputClass} type="number" step="0.01" value={debtForm.current_balance} onChange={(event) => setDebtForm({ ...debtForm, current_balance: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-debt-interest-rate" label="Interest rate percent" helperText="Enter the annual rate as a percent, not a decimal.">
                <input id="finance-debt-interest-rate" className={inputClass} type="number" step="0.01" value={debtForm.interest_rate} onChange={(event) => setDebtForm({ ...debtForm, interest_rate: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-debt-minimum-payment" label="Minimum payment">
                <input id="finance-debt-minimum-payment" className={inputClass} type="number" step="0.01" value={debtForm.minimum_payment} onChange={(event) => setDebtForm({ ...debtForm, minimum_payment: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-debt-priority" label="Payoff priority">
                <Select id="finance-debt-priority" value={debtForm.priority} onChange={(value) => setDebtForm({ ...debtForm, priority: value })} options={["high", "medium", "low"]} />
              </FormField>
              <Checkbox label="Active" checked={debtForm.active} onChange={(checked) => setDebtForm({ ...debtForm, active: checked })} />
              <SaveButton isSaving={isSaving} label={editingDebtId ? "Save debt" : "Create debt"} />
            </form>
          }
          listTitle="Debts"
          rows={debts.map((debt) => ({
            key: String(debt.id),
            title: debt.name,
            meta: `${money(debt.current_balance)} · min ${money(debt.minimum_payment)} · ${debt.interest_rate}%`,
            action: () => {
              setEditingDebtId(debt.id);
              setDebtForm({ ...debt });
            },
          }))}
        />
      ) : null}

      {view === "goals" ? (
        <CrudPanel
          title={editingGoalId ? "Edit Savings Goal" : "Create Savings Goal"}
          form={
            <form onSubmit={saveGoal} className="grid gap-3">
              <FormField id="finance-goal-name" label="Goal name" required>
                <input id="finance-goal-name" className={inputClass} placeholder="Example: Emergency fund" value={goalForm.name} onChange={(event) => setGoalForm({ ...goalForm, name: event.target.value })} />
              </FormField>
              <FormField id="finance-goal-target" label="Target amount">
                <input id="finance-goal-target" className={inputClass} type="number" step="0.01" value={goalForm.target_amount} onChange={(event) => setGoalForm({ ...goalForm, target_amount: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-goal-current" label="Current amount">
                <input id="finance-goal-current" className={inputClass} type="number" step="0.01" value={goalForm.current_amount} onChange={(event) => setGoalForm({ ...goalForm, current_amount: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-goal-date" label="Target date" optional>
                <input id="finance-goal-date" className={inputClass} type="date" value={goalForm.target_date ?? ""} onChange={(event) => setGoalForm({ ...goalForm, target_date: event.target.value || null })} />
              </FormField>
              <FormField id="finance-goal-contribution" label="Monthly contribution">
                <input id="finance-goal-contribution" className={inputClass} type="number" step="0.01" value={goalForm.monthly_contribution} onChange={(event) => setGoalForm({ ...goalForm, monthly_contribution: Number(event.target.value) })} />
              </FormField>
              <FormField id="finance-goal-priority" label="Goal priority">
                <Select id="finance-goal-priority" value={goalForm.priority} onChange={(value) => setGoalForm({ ...goalForm, priority: value })} options={["high", "medium", "low"]} />
              </FormField>
              <Checkbox label="Active" checked={goalForm.active} onChange={(checked) => setGoalForm({ ...goalForm, active: checked })} />
              <SaveButton isSaving={isSaving} label={editingGoalId ? "Save goal" : "Create goal"} />
            </form>
          }
          listTitle="Savings Goals"
          rows={goals.map((goal) => ({
            key: String(goal.id),
            title: goal.name,
            meta: `${money(goal.current_amount)} of ${money(goal.target_amount)} · ${money(goal.monthly_contribution)}/mo`,
            action: () => {
              setEditingGoalId(goal.id);
              setGoalForm({ ...goal });
            },
          }))}
        />
      ) : null}

      {view === "imports" ? (
        <section className="grid gap-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Import Status">
              <div className="grid gap-3 text-sm">
                <div className="grid gap-2 rounded-md border border-stone-200 bg-stone-50 p-3">
                  <span className="font-medium text-slate-900">Watched Folder</span>
                  <span className="break-all text-stone-600">{importStatus?.inbox_folder ?? "Loading"}</span>
                </div>
                <div className="grid gap-2 sm:grid-cols-3">
                  <StatusPill label="Watcher" value={importStatus?.watcher_running ? "running" : "not running"} />
                  <StatusPill label="Inbox files" value={String(importStatus?.pending_inbox_files ?? 0)} />
                  <StatusPill label="Processing" value={String(importStatus?.processing_count ?? 0)} />
                </div>
                <div className="flex flex-wrap gap-2">
                  {importStatus?.watcher_enabled ? (
                    <button type="button" className={buttonClass} onClick={openInbox}>
                      Open Finance Inbox
                    </button>
                  ) : (
                    <span className="inline-flex min-h-10 items-center rounded-md border border-stone-200 bg-stone-100 px-3 py-2 text-sm font-semibold text-stone-600">
                      Local folder watcher disabled
                    </span>
                  )}
                  <button type="button" className={secondaryButtonClass} onClick={runScanNow} disabled={isSaving}>
                    Scan Now
                  </button>
                  <button type="button" className={secondaryButtonClass} onClick={cleanupImports} disabled={isSaving}>
                    Cleanup Archive
                  </button>
                </div>
              </div>
            </Panel>

            <Panel title="Upload Finance File">
              <form onSubmit={uploadImportFile} className="grid gap-3">
                <p className="text-sm text-stone-600">
                  Upload TD or Amex exports here when the app is deployed. Supported files: CSV, OFX, QFX, and PDF.
                </p>
                <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                  Choose the account if the downloaded file has a generic filename. This prevents imports from being mapped to the wrong account.
                </p>
                <FormField id="finance-upload-account" label="Finance account" helperText="Choose the account if the downloaded file has a generic filename. Use auto-detect only when you are not sure.">
                  <select
                    id="finance-upload-account"
                    className={inputClass}
                    aria-describedby={fieldDescribedBy("finance-upload-account", "Choose the account if the downloaded file has a generic filename. Use auto-detect only when you are not sure.")}
                    value={uploadAccountId}
                    onChange={(event) => setUploadAccountId(event.target.value)}
                  >
                    <option value="">Auto-detect / Not sure</option>
                    {uploadAccountOptions().map((account) => (
                      <option key={account.id} value={account.id}>
                        {account.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField id="finance-upload-file" label="Bank export or statement file" required helperText="Upload CSV, OFX, QFX, or PDF files downloaded from your bank.">
                  <input
                    id="finance-upload-file"
                    ref={uploadFileInputRef}
                    className={inputClass}
                    type="file"
                    accept=".csv,.ofx,.qfx,.pdf"
                    aria-describedby={fieldDescribedBy("finance-upload-file", "Upload CSV, OFX, QFX, or PDF files downloaded from your bank.")}
                    onChange={(event) => {
                      setUploadFile(event.target.files?.[0] ?? null);
                      if (event.target.files?.[0]) {
                        setError(null);
                      }
                    }}
                  />
                </FormField>
                {uploadFile ? (
                  <p className="rounded-md border border-cyan-100 bg-cyan-50 px-3 py-2 text-sm text-cyan-950">
                    Ready to import: <span className="font-semibold">{uploadFile.name}</span>
                  </p>
                ) : (
                  <p className="text-sm text-stone-500">No file selected yet.</p>
                )}
                <button type="submit" className={buttonClass} disabled={isSaving}>
                  {isSaving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  {uploadFile ? "Upload and import" : "Choose file to import"}
                </button>
              </form>
            </Panel>

            <Panel title="Archive/Cleanup Settings">
              {importSettings ? (
                <form onSubmit={saveImportSettings} className="grid gap-3">
                  <FormField id="finance-default-watch-folder" label="Default import folder" helperText="Local mode only. Production uploads use the upload form instead of a folder watcher.">
                    <input id="finance-default-watch-folder" aria-describedby={fieldDescribedBy("finance-default-watch-folder", "Local mode only. Production uploads use the upload form instead of a folder watcher.")} className={inputClass} value={importSettings.default_watch_folder} onChange={(event) => setImportSettings({ ...importSettings, default_watch_folder: event.target.value })} />
                  </FormField>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <FormField id="finance-archive-retention" label="Successful file retention days" helperText="How long to keep archived CSV/OFX/QFX files.">
                      <input id="finance-archive-retention" className={inputClass} type="number" value={importSettings.archive_retention_days} onChange={(event) => setImportSettings({ ...importSettings, archive_retention_days: Number(event.target.value) })} />
                    </FormField>
                    <FormField id="finance-pdf-retention" label="PDF retention days" helperText="PDF statements are kept longer by default.">
                      <input id="finance-pdf-retention" className={inputClass} type="number" value={importSettings.pdf_retention_days} onChange={(event) => setImportSettings({ ...importSettings, pdf_retention_days: Number(event.target.value) })} />
                    </FormField>
                    <FormField id="finance-duplicate-retention" label="Duplicate retention days" helperText="How long duplicate uploads stay in the duplicate archive.">
                      <input id="finance-duplicate-retention" className={inputClass} type="number" value={importSettings.duplicate_file_retention_days} onChange={(event) => setImportSettings({ ...importSettings, duplicate_file_retention_days: Number(event.target.value) })} />
                    </FormField>
                    <FormField id="finance-failed-retention" label="Failed file retention days" helperText="Failed files are not auto-deleted unless retention is explicitly configured.">
                      <input id="finance-failed-retention" className={inputClass} type="number" value={importSettings.failed_file_retention_days} onChange={(event) => setImportSettings({ ...importSettings, failed_file_retention_days: Number(event.target.value) })} />
                    </FormField>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Checkbox label="Watcher enabled" checked={importSettings.watcher_enabled} onChange={(checked) => setImportSettings({ ...importSettings, watcher_enabled: checked })} />
                    <Checkbox label="Auto-import CSV" checked={importSettings.auto_import_csv} onChange={(checked) => setImportSettings({ ...importSettings, auto_import_csv: checked })} />
                    <Checkbox label="Auto-import OFX/QFX" checked={importSettings.auto_import_ofx_qfx} onChange={(checked) => setImportSettings({ ...importSettings, auto_import_ofx_qfx: checked })} />
                    <Checkbox label="Require PDF review" checked={importSettings.require_review_for_pdf} onChange={(checked) => setImportSettings({ ...importSettings, require_review_for_pdf: checked })} />
                  </div>
                  <SaveButton isSaving={isSaving} label="Save settings" />
                </form>
              ) : null}
            </Panel>
          </div>

          <Panel title="Recent Import Runs">
            <DataToolbar
              searchValue={importQuery}
              onSearchChange={(value) => {
                setImportQuery(value);
                setImportPage(1);
              }}
              searchLabel="Search imports"
              searchPlaceholder="Filename, account, or error"
              filters={[
                {
                  key: "status",
                  label: "Status",
                  value: importStatusFilter,
                  onChange: (value) => {
                    setImportStatusFilter(value);
                    setImportPage(1);
                  },
                  options: [
                    { value: "", label: "All statuses" },
                    ...Array.from(new Set(importRuns.map((run) => run.status))).sort().map((status) => ({ value: status, label: status.split("_").join(" ") })),
                  ],
                },
              ]}
              sortValue={importSort}
              onSortChange={(value) => {
                setImportSort(value);
                setImportPage(1);
              }}
              sortOptions={[
                { value: "started-desc", label: "Newest import" },
                { value: "started-asc", label: "Oldest import" },
                { value: "review-desc", label: "Most review rows" },
                { value: "status", label: "Status" },
                { value: "filename", label: "Filename A-Z" },
              ]}
              resultCount={filteredImportRuns.length}
              totalCount={importRuns.length}
            />
            <ImportRunTable runs={pagedImportRuns} onSelect={selectImportRun} accountName={accountName} />
            <PaginationControls page={importSafePage} pageSize={importPageSize} totalItems={filteredImportRuns.length} onPageChange={setImportPage} />
          </Panel>

          {selectedRunId && selectedRunRows ? (
            <Panel title="Import Run Detail">
              {selectedRun ? (
                <div className="mb-4 grid gap-3 rounded-md border border-stone-200 bg-stone-50 p-3 text-sm md:grid-cols-4">
                  <StatusPill label="Selected account" value={selectedRun.selected_account_name ?? "Auto-detect / Not sure"} />
                  <StatusPill label="Detected account" value={selectedRun.detected_account_name ?? "Unmapped"} />
                  <StatusPill label="Final account" value={accountName(selectedRun.final_account_id)} />
                  <StatusPill label="Resolution" value={selectedRun.account_resolution_status} />
                  {selectedRun.account_resolution_status === "mismatch" ? (
                    <div className="md:col-span-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-rose-800">
                      This import needs account confirmation before rows should be approved. {selectedRun.error_message ?? ""}
                    </div>
                  ) : null}
                  {selectedRun.status === "needs_mapping" || selectedRun.account_resolution_status === "mismatch" || selectedRun.requires_review ? (
                    <div className="md:col-span-4 flex flex-col gap-2 sm:flex-row sm:items-center">
                      <select
                        className={inputClass}
                        aria-label="Final finance account for this import"
                        value={mappingAccountByRun[selectedRun.id] ?? selectedRun.final_account_id ?? selectedRun.selected_account_id ?? selectedRun.detected_account_id ?? ""}
                        onChange={(event) => setMappingAccountByRun({ ...mappingAccountByRun, [selectedRun.id]: event.target.value })}
                      >
                        <option value="">Choose final account</option>
                        {accounts.filter((account) => account.active).map((account) => (
                          <option key={account.id} value={account.id}>
                            {account.name}
                          </option>
                        ))}
                      </select>
                      <button type="button" className={secondaryButtonClass} onClick={() => void mapRunToAccount(selectedRun.id)} disabled={isSaving}>
                        Confirm / change account
                      </button>
                    </div>
                  ) : null}
                </div>
              ) : null}
              <SimpleList
                empty="No rows for this run."
                rows={[
                  ...selectedRunRows.raw_transactions.map((row) => ({
                    key: `raw-${row.id}`,
                    title: row.parsed_description ?? "Unmapped row",
                    meta: `${row.status} · ${row.parsed_date ?? "no date"} · ${row.parsed_amount ?? ""} ${row.parsed_currency ?? ""}`,
                  })),
                  ...selectedRunRows.statement_transactions.map((row) => ({
                    key: `statement-${row.id}`,
                    title: row.parsed_description ?? "Statement row",
                    meta: `${row.status} · ${row.parsed_date ?? "no date"} · ${row.parsed_amount ?? ""} ${row.parsed_currency ?? ""}`,
                  })),
                ]}
              />
            </Panel>
          ) : null}

          <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
            <Panel title="Files Needing Review">
              <div className="mb-4 grid gap-3 sm:grid-cols-3">
                <select className={inputClass} value={reviewAccountFilter} onChange={(event) => setReviewAccountFilter(event.target.value)}>
                  <option value="">All accounts</option>
                  {accounts.map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.name}
                    </option>
                  ))}
                </select>
                <select className={inputClass} value={reviewTypeFilter} onChange={(event) => setReviewTypeFilter(event.target.value)}>
                  <option value="">All types</option>
                  {["expense", "income", "transfer", "payment", "refund", "fee", "interest", "purchase", "unknown"].map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <button type="button" className={secondaryButtonClass} onClick={bulkApproveRows} disabled={selectedRawIds.length + selectedStatementIds.length === 0 || isSaving}>
                    Approve selected
                  </button>
                  <button type="button" className={secondaryButtonClass} onClick={bulkExcludeRows} disabled={selectedRawIds.length + selectedStatementIds.length === 0 || isSaving}>
                    Exclude selected
                  </button>
                </div>
              </div>
              <div className="grid gap-3">
                {filteredRawRows.map((row) => (
                  <ReviewRowCard
                    key={row.id}
                    row={row}
                    accountName={accountName(row.account_id)}
                    categoryName={categoryName(row.suggested_category_id)}
                    selected={selectedRawIds.includes(row.id)}
                    dirty={openReviewRow?.type === "raw" && openReviewRow.id === row.id && reviewDrawerDirty}
                    onToggle={() => toggleRawSelection(row.id)}
                    onOpen={() => void requestOpenReviewRow({ type: "raw", id: row.id })}
                  />
                ))}
                {filteredStatementRows.map((row) => (
                  <StatementReviewRowCard
                    key={row.id}
                    row={row}
                    selected={selectedStatementIds.includes(row.id)}
                    dirty={openReviewRow?.type === "statement" && openReviewRow.id === row.id && reviewDrawerDirty}
                    onToggle={() => toggleStatementSelection(row.id)}
                    onOpen={() => void requestOpenReviewRow({ type: "statement", id: row.id })}
                  />
                ))}
                {filteredRawRows.length === 0 && filteredStatementRows.length === 0 ? <p className="text-sm text-stone-500">No rows need review.</p> : null}
              </div>
            </Panel>

            <Panel title="Failed Imports">
              <SimpleList
                empty="No import hiccups."
                rows={failedRuns.map((run) => ({
                  key: String(run.id),
                  title: run.original_filename,
                  meta: `${run.error_message ?? "Failed"} · ${run.started_at}`,
                  action: () => selectImportRun(run.id),
                }))}
              />
            </Panel>
          </div>

          {openRawReviewRow ? (
            <ReviewRowDrawer
              row={openRawReviewRow}
              accounts={accounts}
              categories={categories}
              accountName={accountName(openRawReviewRow.account_id)}
              categoryName={categoryName(openRawReviewRow.suggested_category_id)}
              onClose={requestCloseReviewRow}
              onSavedClose={closeSavedReviewRow}
              onPatch={(update) => patchRawRow(openRawReviewRow.id, update)}
              onApprove={() => approveRawRow(openRawReviewRow.id)}
              onExclude={() => excludeRawRow(openRawReviewRow.id)}
              onCreateRule={() => {
                setRuleForm({
                  ...initialRule,
                  name: openRawReviewRow.parsed_merchant || openRawReviewRow.parsed_description || "Imported merchant",
                  merchant_contains: openRawReviewRow.parsed_merchant || openRawReviewRow.parsed_description || "",
                  account_id: openRawReviewRow.account_id,
                  transaction_type: openRawReviewRow.parsed_transaction_type || "expense",
                });
                showMessage("Rule draft filled from this row.");
              }}
              onDirtyChange={setReviewDrawerDirty}
              onConfirmUnsavedAction={confirmUnsavedReviewAction}
            />
          ) : null}

          {openStatementReviewRow ? (
            <StatementReviewRowDrawer
              row={openStatementReviewRow}
              onClose={requestCloseReviewRow}
              onSavedClose={closeSavedReviewRow}
              onPatch={(update) => patchStatementRow(openStatementReviewRow.id, update)}
              onApprove={() => approveStatementRow(openStatementReviewRow.id)}
              onExclude={() => excludeStatementRow(openStatementReviewRow.id)}
              onDirtyChange={setReviewDrawerDirty}
              onConfirmUnsavedAction={confirmUnsavedReviewAction}
            />
          ) : null}

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Statement Imports">
              <SimpleList
                empty="No statements imported."
                rows={statements.map((statement) => ({
                  key: String(statement.id),
                  title: `${statement.institution ?? "Statement"} ${statement.statement_period_start ?? ""} ${statement.statement_period_end ? `to ${statement.statement_period_end}` : ""}`,
                  meta: `${statement.payment_due_date ?? "no due date"} · ${statement.new_balance ?? 0} ${statement.currency ?? ""}`,
                  action: () => selectStatement(statement.id),
                }))}
              />
              {selectedStatementId ? (
                <div className="mt-4 grid gap-3">
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className={secondaryButtonClass} onClick={() => approveStatementImport(selectedStatementId)} disabled={isSaving}>
                      Approve statement
                    </button>
                    <button type="button" className={secondaryButtonClass} onClick={() => rejectStatementImport(selectedStatementId)} disabled={isSaving}>
                      Reject statement
                    </button>
                  </div>
                  <SimpleList
                    empty="No parsed statement rows."
                    rows={selectedStatementRows.map((row) => ({
                      key: String(row.id),
                      title: row.parsed_description ?? "Statement row",
                      meta: `${row.status} · ${row.parsed_date ?? ""} · ${row.parsed_amount ?? ""} ${row.parsed_currency ?? ""}`,
                    }))}
                  />
                </div>
              ) : null}
            </Panel>

            <Panel title="Account Mapping">
              <form onSubmit={saveAlias} className="mb-5 grid gap-3">
                <FormField id="finance-alias-account" label="Account" helperText="Use this when the app cannot confidently tell which account a file belongs to.">
                  <select id="finance-alias-account" aria-describedby={fieldDescribedBy("finance-alias-account", "Use this when the app cannot confidently tell which account a file belongs to.")} className={inputClass} value={aliasForm.account_id || ""} onChange={(event) => setAliasForm({ ...aliasForm, account_id: Number(event.target.value) })}>
                    <option value="">Choose account</option>
                    {accounts.map((account) => (
                      <option key={account.id} value={account.id}>
                        {account.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField id="finance-alias-type" label="Alias type" helperText="Filename aliases help local watcher imports. PDF text and last-4 aliases help statements.">
                  <Select id="finance-alias-type" value={aliasForm.alias_type} onChange={(value) => setAliasForm({ ...aliasForm, alias_type: value })} options={["filename_contains", "pdf_text_contains", "account_last4", "manual"]} />
                </FormField>
                <FormField id="finance-alias-value" label="Alias value" helperText="Example: infinite, chequing, american express, or the card last 4.">
                  <input id="finance-alias-value" className={inputClass} placeholder="Example: infinite" value={aliasForm.alias_value} onChange={(event) => setAliasForm({ ...aliasForm, alias_value: event.target.value })} />
                </FormField>
                <FormField id="finance-alias-institution" label="Institution" optional>
                  <input id="finance-alias-institution" className={inputClass} placeholder="Example: TD" value={aliasForm.institution ?? ""} onChange={(event) => setAliasForm({ ...aliasForm, institution: event.target.value })} />
                </FormField>
                <FormField id="finance-alias-priority" label="Priority" helperText="Higher priority aliases win when multiple aliases match.">
                  <input id="finance-alias-priority" className={inputClass} type="number" value={aliasForm.priority} onChange={(event) => setAliasForm({ ...aliasForm, priority: Number(event.target.value) })} />
                </FormField>
                <Checkbox label="Active" checked={aliasForm.active} onChange={(checked) => setAliasForm({ ...aliasForm, active: checked })} />
                <SaveButton isSaving={isSaving} label={editingAliasId ? "Save alias" : "Add alias"} />
              </form>
              <SimpleList
                empty="No aliases yet."
                rows={aliases.map((alias) => ({
                  key: String(alias.id),
                  title: `${accountName(alias.account_id)} · ${alias.alias_type}`,
                  meta: `${alias.alias_value} · priority ${alias.priority}`,
                  action: () => {
                    setEditingAliasId(alias.id);
                    setAliasForm({ ...alias });
                  },
                }))}
              />
              <div className="mt-5">
                {unmappedRuns.length === 0 ? <p className="text-sm text-stone-500">No unmapped imports.</p> : null}
                <div className="grid gap-3">
                  {unmappedRuns.map((run) => (
                    <div key={run.id} className="grid gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                      <button type="button" className="text-left" onClick={() => selectImportRun(run.id)}>
                        <span className="block font-medium text-slate-900">{run.original_filename}</span>
                        <span className="text-sm text-stone-500">{run.detected_institution ?? "unknown"} · {run.started_at}</span>
                      </button>
                      <div className="grid gap-2 sm:grid-cols-[1fr_auto] sm:items-end">
                        <FormField id={`finance-map-run-${run.id}`} label="Final account" helperText="Choose the account before importing rows from this file.">
                          <select id={`finance-map-run-${run.id}`} className={inputClass} value={mappingAccountByRun[run.id] ?? ""} onChange={(event) => setMappingAccountByRun({ ...mappingAccountByRun, [run.id]: event.target.value })}>
                            <option value="">Map to account</option>
                            {accounts.map((account) => (
                              <option key={account.id} value={account.id}>{account.name}</option>
                            ))}
                          </select>
                        </FormField>
                        <button type="button" className={secondaryButtonClass} onClick={() => mapRunToAccount(run.id)} disabled={isSaving}>
                          Map import
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </Panel>
          </div>

          <Panel title="Import Rules">
            <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
              <form onSubmit={saveImportRule} className="grid gap-3">
                <FormField id="finance-rule-name" label="Rule name" required helperText="A short label for this categorization rule.">
                  <input id="finance-rule-name" className={inputClass} placeholder="Example: Grocery stores" value={ruleForm.name} onChange={(event) => setRuleForm({ ...ruleForm, name: event.target.value })} />
                </FormField>
                <FormField id="finance-rule-merchant" label="Merchant contains" optional helperText="Match part of the merchant name.">
                  <input id="finance-rule-merchant" className={inputClass} placeholder="Example: Loblaws" value={ruleForm.merchant_contains ?? ""} onChange={(event) => setRuleForm({ ...ruleForm, merchant_contains: event.target.value })} />
                </FormField>
                <FormField id="finance-rule-description" label="Description contains" optional helperText="Match text from the raw bank description.">
                  <input id="finance-rule-description" className={inputClass} placeholder="Example: grocery" value={ruleForm.description_contains ?? ""} onChange={(event) => setRuleForm({ ...ruleForm, description_contains: event.target.value })} />
                </FormField>
                <div className="grid gap-3 sm:grid-cols-2">
                  <FormField id="finance-rule-min" label="Minimum amount" optional>
                    <input id="finance-rule-min" className={inputClass} type="number" step="0.01" placeholder="0.00" value={ruleForm.amount_min ?? ""} onChange={(event) => setRuleForm({ ...ruleForm, amount_min: asNullableNumber(event.target.value) })} />
                  </FormField>
                  <FormField id="finance-rule-max" label="Maximum amount" optional>
                    <input id="finance-rule-max" className={inputClass} type="number" step="0.01" placeholder="100.00" value={ruleForm.amount_max ?? ""} onChange={(event) => setRuleForm({ ...ruleForm, amount_max: asNullableNumber(event.target.value) })} />
                  </FormField>
                </div>
                <FormField id="finance-rule-account" label="Account" optional>
                  <select id="finance-rule-account" className={inputClass} value={ruleForm.account_id ?? ""} onChange={(event) => setRuleForm({ ...ruleForm, account_id: asNullableNumber(event.target.value) })}>
                    <option value="">Any account</option>
                    {accounts.map((account) => (
                      <option key={account.id} value={account.id}>
                        {account.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField id="finance-rule-category" label="Suggested category" optional helperText="Rules suggest categories; they do not overwrite reviewed user choices.">
                  <select id="finance-rule-category" aria-describedby={fieldDescribedBy("finance-rule-category", "Rules suggest categories; they do not overwrite reviewed user choices.")} className={inputClass} value={ruleForm.category_id ?? ""} onChange={(event) => setRuleForm({ ...ruleForm, category_id: asNullableNumber(event.target.value) })}>
                    <option value="">No category</option>
                    {categories.map((category) => (
                      <option key={category.id} value={category.id}>
                        {category.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField id="finance-rule-transaction-type" label="Transaction type">
                  <Select id="finance-rule-transaction-type" value={ruleForm.transaction_type ?? "expense"} onChange={(value) => setRuleForm({ ...ruleForm, transaction_type: value })} options={["expense", "income", "transfer", "payment", "refund", "fee", "interest", "unknown"]} />
                </FormField>
                <Checkbox label="Active" checked={ruleForm.active} onChange={(checked) => setRuleForm({ ...ruleForm, active: checked })} />
                <SaveButton isSaving={isSaving} label={editingRuleId ? "Save rule" : "Create rule"} />
              </form>
              <div className="grid gap-3">
                {importRules.length === 0 ? <p className="text-sm text-stone-500">No import rules yet.</p> : null}
                {importRules.map((rule) => (
                  <div key={rule.id} className="flex flex-col gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <p className="font-medium text-slate-900">{rule.name}</p>
                      <p className="mt-1 text-sm text-stone-500">
                        {rule.merchant_contains || rule.description_contains || "match"} · {categoryName(rule.category_id)} · {rule.transaction_type ?? "no type"}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        className={secondaryButtonClass}
                        onClick={() => {
                          setEditingRuleId(rule.id);
                          setRuleForm({ ...rule });
                        }}
                      >
                        Edit
                      </button>
                      <button type="button" className={secondaryButtonClass} onClick={() => applyRule(rule.id)} disabled={isSaving}>
                        Apply
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </Panel>
        </section>
      ) : null}

      {isLoading ? <LoadingState label="Loading finance data" /> : null}
    </section>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
      <h3 className="mb-4 text-lg font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function SimpleList({
  empty,
  rows,
}: {
  empty: string;
  rows: Array<{ key: string; title: string; meta: string; action?: () => void }>;
}) {
  if (rows.length === 0) {
    return <EmptyState title={empty} description="Use the actions in this section when you are ready to add or import finance data." className="py-5" />;
  }

  return (
    <div className="grid gap-3">
      {rows.map((row) => (
        <div key={row.key} className="flex items-start justify-between gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
          <div>
            <p className="font-medium text-slate-900">{row.title}</p>
            <p className="mt-1 text-sm text-stone-500">{row.meta}</p>
          </div>
          {row.action ? (
            <button type="button" className={secondaryButtonClass} onClick={row.action}>
              Edit
            </button>
          ) : null}
        </div>
      ))}
    </div>
  );
}

function DataRows({ empty, rows }: { empty: string; rows: Array<{ key: string; cells: string[] }> }) {
  if (rows.length === 0) {
    return <EmptyState title={empty} className="py-5" />;
  }

  return (
    <div className="grid gap-2">
      {rows.map((row) => (
        <div key={row.key} className="grid gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm md:grid-cols-4">
          {row.cells.map((cell, index) => (
            <span key={`${row.key}-${index}`}>{cell}</span>
          ))}
        </div>
      ))}
    </div>
  );
}

function StatusPill({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
      <p className="text-xs text-stone-500">{label}</p>
      <p className="mt-1 font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function ImportRunTable({ runs, onSelect, accountName }: { runs: FinanceImportRun[]; onSelect: (runId: number) => void; accountName: (accountId: number | null) => string }) {
  return (
    <DataTable
      rows={runs}
      getRowKey={(run) => run.id}
      emptyTitle="No finance import runs yet."
      emptyDescription="Upload a statement/export or scan the local inbox to start the import review flow."
      mobileTitle={(run) => run.original_filename}
      mobileMeta={(run) => `${run.started_at} · ${run.rows_imported}/${run.rows_found} imported`}
      mobileBadges={(run) => <StatusBadge status={run.status} />}
      columns={[
        {
          key: "file",
          header: "File",
          render: (run) => (
            <button type="button" className="break-all text-left font-semibold text-cyan-800 hover:text-cyan-900" onClick={() => onSelect(run.id)}>
              {run.original_filename}
            </button>
          ),
        },
        { key: "selected", header: "Selected", render: (run) => run.selected_account_name ?? "Auto" },
        { key: "detected", header: "Detected", render: (run) => run.detected_account_name ?? "Unmapped" },
        { key: "final", header: "Final", render: (run) => accountName(run.final_account_id) },
        { key: "resolution", header: "Resolution", render: (run) => <StatusBadge status={run.account_resolution_status} /> },
        { key: "status", header: "Status", render: (run) => <StatusBadge status={run.status} /> },
        { key: "rows", header: "Rows", render: (run) => run.rows_found },
        { key: "imported", header: "Imported", render: (run) => run.rows_imported },
        { key: "duplicates", header: "Duplicates", render: (run) => run.rows_skipped_duplicate },
        { key: "review", header: "Review", render: (run) => run.rows_needing_review },
        { key: "errors", header: "Errors", render: (run) => <span className="line-clamp-2 text-rose-700">{run.error_message ?? ""}</span> },
        { key: "started", header: "Started", render: (run) => run.started_at },
        { key: "finished", header: "Finished", render: (run) => run.finished_at ?? "" },
      ]}
    />
  );
}

function ReviewRowCard({
  row,
  accountName,
  categoryName,
  selected,
  onToggle,
  onOpen,
  dirty,
}: {
  row: ImportedTransactionRaw;
  accountName: string;
  categoryName: string;
  selected: boolean;
  onToggle: () => void;
  onOpen: () => void;
  dirty: boolean;
}) {
  const description = row.parsed_description || row.raw_text || "Review row";
  const amount = row.parsed_amount == null ? "No amount" : row.parsed_amount;

  return (
    <div className="grid gap-3 rounded-md border border-stone-200 bg-white p-3 text-sm shadow-sm md:grid-cols-[auto_1fr] md:items-center">
      <input
        type="checkbox"
        className="h-4 w-4 accent-cyan-800"
        checked={selected}
        onChange={onToggle}
        onClick={(event) => event.stopPropagation()}
        aria-label={`Select transaction row ${description}`}
      />
      <button
        type="button"
        className="grid min-w-0 gap-2 rounded-md text-left transition hover:bg-stone-50 focus:outline-none focus:ring-2 focus:ring-cyan-100 md:grid-cols-[1.5fr_0.8fr_0.8fr_0.9fr_0.9fr_0.7fr_auto] md:items-center"
        onClick={onOpen}
        aria-label={`Open transaction row review for ${description}`}
      >
        <span className="min-w-0">
          <span className="block truncate font-semibold text-slate-900">{description}</span>
          <span className="mt-1 block truncate text-xs text-stone-500">{row.parsed_merchant || "No merchant parsed"}</span>
        </span>
        <span className="text-stone-600">{row.parsed_date || "No date"}</span>
        <span className="font-semibold text-slate-900">
          {amount} {row.parsed_currency || ""}
        </span>
        <span className="truncate text-stone-600">{accountName}</span>
        <span className="truncate text-stone-600">{categoryName}</span>
        <span className="text-stone-600">{row.parsed_transaction_type || "unknown"}</span>
        <span className="flex justify-start md:justify-end">
          {dirty ? <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-900">Edited, not saved</span> : <StatusBadge status={row.status} />}
        </span>
      </button>
    </div>
  );
}

function StatementReviewRowCard({
  row,
  selected,
  onToggle,
  onOpen,
  dirty,
}: {
  row: StatementTransactionRaw;
  selected: boolean;
  onToggle: () => void;
  onOpen: () => void;
  dirty: boolean;
}) {
  const description = row.parsed_description || row.raw_text || "Statement row";
  const amount = row.parsed_amount == null ? "No amount" : row.parsed_amount;

  return (
    <div className="grid gap-3 rounded-md border border-stone-200 bg-white p-3 text-sm shadow-sm md:grid-cols-[auto_1fr] md:items-center">
      <input
        type="checkbox"
        className="h-4 w-4 accent-cyan-800"
        checked={selected}
        onChange={onToggle}
        onClick={(event) => event.stopPropagation()}
        aria-label={`Select statement transaction row ${description}`}
      />
      <button
        type="button"
        className="grid min-w-0 gap-2 rounded-md text-left transition hover:bg-stone-50 focus:outline-none focus:ring-2 focus:ring-cyan-100 md:grid-cols-[1.6fr_0.8fr_0.8fr_0.8fr_auto] md:items-center"
        onClick={onOpen}
        aria-label={`Open statement transaction row review for ${description}`}
      >
        <span className="block truncate font-semibold text-slate-900">{description}</span>
        <span className="text-stone-600">{row.parsed_date || "No date"}</span>
        <span className="font-semibold text-slate-900">
          {amount} {row.parsed_currency || ""}
        </span>
        <span className="text-stone-600">{row.parsed_type || "unknown"}</span>
        <span className="flex justify-start md:justify-end">
          {dirty ? <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-900">Edited, not saved</span> : <StatusBadge status={row.status} />}
        </span>
      </button>
    </div>
  );
}

function CrudPanel({
  title,
  form,
  listTitle,
  rows,
}: {
  title: string;
  form: ReactNode;
  listTitle: string;
  rows: Array<{ key: string; title: string; meta: string; action?: () => void }>;
}) {
  return (
    <section className="grid gap-6 lg:grid-cols-[360px_1fr]">
      <Panel title={title}>{form}</Panel>
      <Panel title={listTitle}>
        <SimpleList empty={`No ${listTitle.toLowerCase()} yet.`} rows={rows} />
      </Panel>
    </section>
  );
}

function Checkbox({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
      <input type="checkbox" className="h-4 w-4 accent-cyan-800" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  );
}

function Select({ id, ariaLabel, value, onChange, options }: { id?: string; ariaLabel?: string; value: string; onChange: (value: string) => void; options: string[] }) {
  return (
    <select id={id} aria-label={ariaLabel} className={inputClass} value={value} onChange={(event) => onChange(event.target.value)}>
      {options.map((option) => (
        <option key={option} value={option}>
          {option}
        </option>
      ))}
    </select>
  );
}

function SaveButton({ isSaving, label }: { isSaving: boolean; label: string }) {
  return (
    <button type="submit" className={buttonClass} disabled={isSaving}>
      {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Plus className="h-4 w-4" aria-hidden="true" />}
      {isSaving ? "Saving" : label}
    </button>
  );
}
